"""Fixed-budget, resumable training. No test set is accepted by this runner."""
import argparse
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import time
import numpy as np
import torch
from torch.nn import functional as F
from links import pair_loss, pair_targets
from field import network, features, boundaries, probabilities, tune_threshold

ARMS = ("tiny-plates", "tiny-mix", "context-plates", "context-fixtures",
        "context-mix", "context-geometry", "links-plates", "links-fixtures", "links-mix")


def now():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def source_hashes():
    # A Windows checkout and the Linux notebook may use different line endings.
    return [sha256(Path(__file__).with_name(name).read_text(encoding="utf8").encode("utf8")).hexdigest()
            for name in ("field.py","train.py","links.py","measure.py")]


def atomic(path, writer):
    tmp = path.with_suffix(path.suffix+".partial")
    writer(tmp)
    tmp.replace(path)


def write(path, row):
    atomic(path, lambda p: p.write_text(json.dumps(row,indent=2,allow_nan=False),encoding="utf8"))


def read_data(path):
    with np.load(path, allow_pickle=False) as f:
        if set(f.files) != {"rgb","faces","normals","depth","source","group"}:
            raise ValueError("unexpected training archive fields")
        data = {k:f[k] for k in f.files}
    src, groups = data["source"], data["group"]
    if src.ndim != 1 or groups.shape != src.shape or set(src.tolist()) != {0,1,2,3}:
        raise ValueError("expected 0 plates, 1 fixtures, 2 machines, 3 validation")
    if any(a.dtype.kind not in "iu" for a in (src, groups, data["faces"])):
        raise ValueError("expected integer labels")
    if np.intersect1d(groups[src==3],groups[src!=3]).size:
        raise ValueError("parent crosses validation split")
    n = len(src)
    dims = (n,88,88)
    for key in ("rgb","faces","normals","depth"):
        a = data[key]
        if a.shape != (dims+(3,) if key in ("rgb","normals") else dims):
            raise ValueError("unexpected shape: "+key)
        if not np.isfinite(a).all():
            raise ValueError("nonfinite training data")
    if (data["rgb"].dtype != np.uint8 or data["normals"].dtype != np.int8
            or data["faces"].min()<0 or not (data["faces"]>0).any((1,2)).all()
            or data["depth"].min()<0 or data["depth"].max()>1):
        raise ValueError("invalid image, region mask or geometric target")
    hashes = [sha256(r.tobytes()).digest() for r in data["rgb"]]
    train = {h for h,s in zip(hashes,src) if s!=3}
    if any(s==3 and h in train for h,s in zip(hashes,src)):
        raise ValueError("RGB frame crosses validation split")
    return data


def setup(device, seed):
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    torch.set_num_threads(4)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    return device


def schedule(seed, steps, src, mode):
    rng = np.random.default_rng(seed)
    counts = {"plates":(24,0,0), "fixtures":(12,12,0),
              "mix":(12,6,6), "geometry":(12,6,6)}[mode]
    return np.concatenate([rng.choice(np.flatnonzero(src==k),size=(steps,count))
                           for k,count in enumerate(counts) if count],axis=1)


def train(path, folder, arm, seed, steps=1200, interval=100,
          device="auto", resume=False, stop=None):
    if (arm not in ARMS or steps < 1 or interval < 1 or seed<0
            or (stop is not None and (stop%interval or not 0<stop<=steps))):
        raise ValueError("invalid run parameters")
    device = setup(device,seed)
    arch, mode = arm.split("-")
    config = dict(arm=arm, seed=seed, steps=steps, interval=interval,
                  data=digest(path), code=source_hashes())
    data=read_data(path)
    src=data["source"]
    valid=src==3
    # Only the training indices are sampled. Validation frames are used for selection.
    draws=schedule(seed,steps,src,mode)
    if valid[draws].any():
        raise ValueError("validation leakage")
    if not resume:
        folder.mkdir(parents=True,exist_ok=False)
    path_ck=folder/"latest.pt"
    model=network("context" if arch=="links" else arch).to(device)
    opt=torch.optim.AdamW(model.parameters(),lr=.0025,weight_decay=.01)
    lr=torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.00015)
    started=now()
    history=[]
    best=-1.
    best_state=None
    start=0
    if resume:
        ck=torch.load(path_ck,map_location="cpu",weights_only=True)
        if ck["config"] != config:
            raise ValueError("run, data or code differs from checkpoint")
        model.load_state_dict(ck["model"])
        opt.load_state_dict(ck["optimizer"])
        lr.load_state_dict(ck["scheduler"])
        start=ck["step"]
        best,best_state,history,started=ck["best"],ck["selected"],ck["history"],ck["started"]
    rgb=torch.as_tensor(data["rgb"],device=device).permute(0,3,1,2)
    mask=torch.as_tensor(data["faces"]>0,device=device)
    edges=boundaries(data["faces"])
    targets=torch.as_tensor(edges,device=device).float()
    weight=targets.new_tensor(2.)
    if arch=="links":
        cuts=torch.as_tensor(pair_targets(data["faces"]),device=device)
    if mode=="geometry":
        normals=torch.as_tensor(data["normals"],device=device).permute(0,3,1,2)
        depth=torch.as_tensor(data["depth"],device=device)
    aug=torch.Generator(device=device)
    tick=time.perf_counter()
    for step in range(start+1,steps+1):
        i=torch.as_tensor(draws[step-1],device=device)
        m=mask[i]
        x=rgb[i].float()/255
        # Stateless per-step randomization makes a resumed draw reproducible.
        aug.manual_seed(seed*1000003+step)
        gains=torch.rand((len(i),2,1,1),device=device,generator=aug)
        x=(x-.5)*(.76+.48*gains[:,:1])+.39+.22*gains[:,1:2]
        noise=torch.randn(x.shape,device=device,generator=aug)
        x=(x+.006*noise).clamp_(0,1)
        model.train()
        out=model(features(x,m))
        y=targets[i]
        loss=F.binary_cross_entropy_with_logits(out[:,0],y,reduction="none",pos_weight=weight)
        loss=((loss*m).sum((1,2))/m.sum((1,2))).mean()
        if arch=="links":
            loss=loss+pair_loss(out[:,1:5],cuts[i])
        if mode=="geometry":
            # The first twelve samples are legacy plates with no measured normals.
            j=i[12:]
            n=F.normalize(out[12:,1:4],dim=1,eps=1e-4)
            angle=1.-(n*(normals[j].float()/127)).sum(1)
            err=(out[12:,4].sigmoid()-depth[j].float()).abs()
            loss=loss+((.12*angle+.10*err)*mask[j]).sum()/mask[j].sum()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        lr.step()
        if step%interval and step!=steps:
            continue
        prob=probabilities(model,data["rgb"][valid],data["faces"][valid]>0)
        if not np.isfinite(prob).all() or not torch.isfinite(loss).item():
            raise ValueError("nonfinite optimization")
        score,t=tune_threshold(prob,edges[valid])
        row=dict(step=step,validation_f1=score,threshold=t,last_batch_loss=loss.item(),
                 elapsed=round(time.perf_counter()-tick,3),jst=now())
        history.append(row)
        if score>best:
            best=score
            best_state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
        state=dict(config=config,started=started,step=step,model=model.state_dict(),
                   optimizer=opt.state_dict(),scheduler=lr.state_dict(),
                   selected=best_state,best=best,history=history)
        atomic(path_ck,lambda p:torch.save(state,p))
        write(folder/"curve.json",history)
        print(arm,seed,step,round(score,4),flush=True)
        if stop is not None and step>=stop and step<steps:
            return None
    winner=max(history,key=lambda h:h["validation_f1"])
    atomic(folder/"weights.pt",lambda p:torch.save(best_state,p))
    meta=dict(config=config,started=started,finished=now(),device=device,torch=str(torch.__version__),
              selected=winner,weights=digest(folder/"weights.pt"))
    write(folder/"run.json",meta)
    return meta


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--arm",choices=ARMS,default="context-mix")
    p.add_argument("--seed",type=int,default=17)
    p.add_argument("--steps",type=int,default=1200)
    p.add_argument("--interval",type=int,default=100)
    p.add_argument("--stop",type=int)
    p.add_argument("--resume",action="store_true")
    p.add_argument("--device",choices=("auto","cuda","cpu"),default="auto")
    a=p.parse_args()
    train(a.archive,a.output,a.arm,a.seed,a.steps,a.interval,a.device,a.resume,a.stop)
