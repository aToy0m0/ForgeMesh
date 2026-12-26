"""Freeze a local comparison, fit matched runs and open the test split once."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import numpy as np
import bundle
import panels
import report
from field import boundaries
from infer import load_bundle, predict
from measure import edge_metrics, region_metrics, segment
from train import ARMS, digest, now, read_data, setup, source_hashes, train, write

ROLES=("plates","fixtures","machines","validation")


def log(root,stage,**info):
    with (root/"events.jsonl").open("a",encoding="utf8") as f:
        f.write(json.dumps(dict(jst=now(),stage=stage,**info),allow_nan=False)+"\n")


def load(path):
    return json.loads(path.read_text(encoding="utf8"),object_pairs_hook=report.unique)


def sources():
    return {f:sha256(Path(__file__).with_name(f).read_text(encoding="utf8").encode()).hexdigest()
            for f in ("train.py","links.py","field.py","panels.py","infer.py","measure.py",
                      "bundle.py","harness.py","report.py")}


def prepare(root,roles,test,arms,seeds,steps=1200,interval=100,metric="f1",scope="assembly"):
    """The first arm is the baseline. Refer to all parents by their capture fingerprints."""
    if root.exists():
        raise FileExistsError(root)
    if (len(arms)<2 or len(set(arms))!=len(arms) or not set(arms)<=set(ARMS)
            or not 1<=len(seeds)<=32 or len(set(seeds))!=len(seeds)
            or not all(type(s) is int and 0<=s<=2**31-1 for s in seeds)
            or not 0<interval<=steps<=1000000 or metric not in report.FULL
            or scope not in ("assembly","isolated","smoke")
            or ((scope=="isolated" or metric=="covering") and
                not all(a.startswith("links-") for a in arms))):
        raise ValueError("invalid comparison plan")
    with TemporaryDirectory(dir=root.parent) as folder:
        work=Path(folder)/"experiment"
        work.mkdir()
        archive=work/"training.npz"
        bundle.pack(archive,roles)
        data=read_data(archive)
        parents=set()
        for captures in roles:
            for f in captures:
                with np.load(f,allow_pickle=False) as z:
                    parents.add(z["parent"].tobytes())
        frames={sha256(x.tobytes()).digest() for x in data["rgb"]}
        groups={}
        inputs=[]
        for f in test:
            with np.load(f,allow_pickle=False) as z:
                parent=z["parent"]
                if parent.dtype!=np.uint8 or parent.shape!=(32,) or parent.tobytes() in parents:
                    raise ValueError("invalid or previously used test parent")
                group=groups.setdefault(parent.tobytes(),len(groups))
                x,y=z["rgb"],z["faces"]
            if (x.dtype!=np.uint8 or x.shape!=(len(x),88,88,3) or y.shape!=x.shape[:3]
                    or y.dtype!=np.uint16 or not len(x) or not (y>0).any((1,2)).all()):
                raise ValueError("expected aligned capture frames")
            for image in x:
                h=sha256(image.tobytes()).digest()
                if h in frames:
                    raise ValueError("test frame reused")
                frames.add(h)
            inputs.append((x,y,np.full(len(x),group)))
        if not 2<=len(groups)<=128:
            raise ValueError("supply 2 to 128 new parent designs")
        testfile=work/"held-out.npz"
        np.savez_compressed(testfile,**{k:np.concatenate(a)
                             for k,a in zip(("rgb","faces","group"),zip(*inputs))})
        plan=dict(created=now(),arms=arms,seeds=seeds,steps=steps,interval=interval,
                  metric=metric,scope=scope,code=sources(),training=digest(archive),
                  heldout=digest(testfile),parents=[h.hex() for h in groups],
                  train=np.bincount(data["source"]).tolist(),
                  captures=[[digest(f) for f in files] for files in [*roles,test]])
        write(work/"plan.json",plan)
        # Private by default, even inside a source checkout.
        (work/".gitignore").write_text("*\n",encoding="ascii")
        log(work,"prepared",plan=digest(work/"plan.json"))
        work.rename(root)


def locked(root):
    first=json.loads((root/"events.jsonl").read_text(encoding="utf8").splitlines()[0])
    cfg=load(root/"plan.json")
    if (first["plan"]!=digest(root/"plan.json") or cfg["code"]!=sources()
            or cfg["training"]!=digest(root/"training.npz")):
        raise ValueError("changed plan, source or training data")
    return cfg


def run_config(cfg,arm,seed):
    return dict(arm=arm,seed=seed,steps=cfg["steps"],interval=cfg["interval"],
                data=cfg["training"],code=source_hashes())


def receive(root,path):
    """Accept weights and JSON from your own completed notebook. Never extract scripts."""
    cfg=locked(root)
    if (root/"frozen.json").exists():
        raise FileExistsError("selection already frozen")
    with ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)):
            raise ValueError("duplicate archive members")
        required=("run.json","curve.json","model/member-0.pt")
        if any(n not in names or z.getinfo(n).file_size>16*1024**2 for n in required):
            raise ValueError("expected one completed notebook run")
        meta=json.loads(z.read("run.json"),object_pairs_hook=report.unique)
        settings=meta["config"]
        arm,seed=settings["arm"],settings["seed"]
        if (arm not in cfg["arms"] or seed not in cfg["seeds"]
                or settings!=run_config(cfg,arm,seed)):
            raise ValueError("notebook configuration differs from plan")
        filename=f"{arm}-{seed}"
        target=root/filename
        if target.exists():
            raise FileExistsError(target)
        with TemporaryDirectory(dir=root) as stage:
            folder=Path(stage)/"run"
            folder.mkdir()
            for n,key in zip(required,("run.json","curve.json","weights.pt")):
                (folder/key).write_bytes(z.read(n))
            if (digest(folder/"weights.pt")!=meta["weights"]
                    or load(folder/"curve.json")[-1]["step"]!=cfg["steps"]):
                raise ValueError("unfinished or changed notebook result")
            folder.rename(target)
    log(root,"received",run=filename,archive=digest(path))


def fit(root,device="auto"):
    cfg=locked(root)
    frozen=root/"frozen.json"
    if frozen.exists():
        raise FileExistsError(frozen)
    selected={}
    for seed in cfg["seeds"]:
        for arm in cfg["arms"]:
            name=f"{arm}-{seed}"
            folder=root/name
            model=root/"models"/name
            model.parent.mkdir(exist_ok=True)
            try:
                if not (folder/"run.json").exists():
                    resume=(folder/"latest.pt").exists()
                    log(root,"resume" if resume else "start",run=name)
                    train(root/"training.npz",folder,arm,seed,cfg["steps"],
                          cfg["interval"],device,resume)
                meta=load(folder/"run.json")
                if (meta["config"]!=run_config(cfg,arm,seed)
                        or meta["weights"]!=digest(folder/"weights.pt")):
                    raise ValueError("mismatched completed run")
                if not model.exists():
                    covering=cfg["metric"]=="covering"
                    bundle.calibrate(root/"training.npz",[folder],model,
                                     isolated=cfg["scope"]=="isolated" and not covering,covering=covering)
                    log(root,"calibrated",run=name,model=digest(model/"model.json"))
                else:
                    history=(json.loads(line) for line in (root/"events.jsonl").read_text().splitlines())
                    if not any(e["stage"]=="calibrated" and e["run"]==name and
                               e["model"]==digest(model/"model.json") for e in history):
                        raise ValueError("unexpected or altered calibration")
                _,card=load_bundle(model)
                if card["members"]!=[meta["weights"]]:
                    raise ValueError("unregistered model member")
                selected[name]=digest(model/"model.json")
            except BaseException as exc:
                log(root,"interrupted",run=name,error=type(exc).__name__)
                raise
    write(frozen,dict(jst=now(),models=selected,plan=digest(root/"plan.json")))
    log(root,"frozen",sha=digest(frozen))



def evaluate(model,x,y):
    nets,card=load_bundle(model)
    if "cut" in card["regions"]:
        p=panels.maps(nets,x,y>0,card["regions"].get("multiview",False))
        labels=(panels.split(q,g>0,card["regions"]) for q,g in zip(p,y))
        scores=p[:,0]
    else:
        scores=predict(nets,x,y>0)
        labels=(segment(q,g>0,card["regions"]) for q,g in zip(scores,y))
    rows=[]
    for lab,s,g in zip(labels,scores,y):
        r=edge_metrics((s>card["threshold"])&(g>0),boundaries(g))
        r.update(region_metrics(lab,g))
        rows.append(r)
    return rows


def score(root):
    cfg=locked(root)
    lock=load(root/"frozen.json")
    history=(json.loads(line) for line in (root/"events.jsonl").read_text().splitlines())
    if (lock["plan"]!=digest(root/"plan.json") or
            not any(e["stage"]=="frozen" and e["sha"]==digest(root/"frozen.json") for e in history)):
        raise ValueError("unexpected model freeze")
    dest=root/"evaluation"
    if dest.exists():
        raise FileExistsError(dest)
    if cfg["heldout"]!=digest(root/"held-out.npz"):
        raise ValueError("test data changed")
    for name,expected in lock["models"].items():
        if digest(root/"models"/name/"model.json")!=expected:
            raise ValueError("calibration changed")
    setup("cpu",17)
    with np.load(root/"held-out.npz",allow_pickle=False) as z:
        x,y,groups=z["rgb"],z["faces"],z["group"]
    results={}
    log(root,"test-opened",selection=digest(root/"frozen.json"))
    with TemporaryDirectory(dir=root) as temp:
        stage=Path(temp)/"scores"
        stage.mkdir()
        for arm in cfg["arms"]:
            blocks=[]
            for seed in cfg["seeds"]:
                name=f"{arm}-{seed}"
                rows=evaluate(root/"models"/name,x,y)
                write(stage/(name+".json"),dict(group=groups.tolist(),rows=rows))
                matrix=np.array([[row[k] for k in report.FULL] for row in rows])
                blocks.append([matrix[groups==g].mean(0).tolist() for g in np.unique(groups)])
            results[arm]=blocks
        baseline=cfg["arms"][0]
        data=report.checked(dict(scope=cfg["scope"],pooling="separate",members=len(cfg["seeds"]),
                            steps=cfg["steps"],train=cfg["train"],views=np.bincount(groups).tolist(),
                            scores=results,diagnostic={},flats={},
                            comparisons=[[a,baseline,cfg["metric"]] for a in cfg["arms"][1:]]))
        write(stage/"scores.json",data)
        stage.rename(dest)
    log(root,"scored",aggregate=digest(dest/"scores.json"),
        evidence={f.name:digest(f) for f in sorted(dest.glob("*.json"))})


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="cmd",required=True)
    commands={k:sub.add_parser(k) for k in ("prepare","fit","receive","score","review")}
    for parser in commands.values():
        parser.add_argument("root",type=Path)
    init=commands["prepare"]
    for role in (*ROLES,"test"):
        init.add_argument("--"+role,nargs="+",type=Path,required=True)
    init.add_argument("--arms",nargs="+",choices=ARMS,default=["context-plates","context-mix"])
    init.add_argument("--seeds",nargs="+",type=int,default=[17,42,73])
    init.add_argument("--steps",type=int,default=1200)
    init.add_argument("--interval",type=int,default=100)
    init.add_argument("--metric",choices=report.FULL,default="f1")
    init.add_argument("--scope",choices=["assembly","isolated","smoke"],default="assembly")
    commands["receive"].add_argument("notebook_zip",type=Path)
    commands["fit"].add_argument("--device",choices=["auto","cpu","cuda"],default="auto")
    commands["review"].add_argument("destination",type=Path)
    args=cli.parse_args()
    root=args.root
    if args.cmd=="prepare":
        prepare(root,[getattr(args,k) for k in ROLES],args.test,args.arms,args.seeds,
                args.steps,args.interval,args.metric,args.scope)
    elif args.cmd=="receive":
        receive(root,args.notebook_zip)
    elif args.cmd=="fit":
        fit(root,args.device)
    elif args.cmd=="score":
        score(root)
    else:
        locked(root)
        src=root/"evaluation/scores.json"
        events=(json.loads(s) for s in (root/"events.jsonl").read_text().splitlines())
        if not any(e["stage"]=="scored" and e["aggregate"]==digest(src) for e in events):
            raise ValueError("unexpected aggregate")
        report.publish(report.read(src),args.destination)
        log(root,"review-copy",archive=digest(args.destination/"review.zip"))
        print("Local review copy created. Nothing was uploaded.")


if __name__=="__main__":
    main()
