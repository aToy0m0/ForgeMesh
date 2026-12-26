"""Build a private training archive or a calibrated model from local files."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import numpy as np
import torch
import panels
from field import network, boundaries, tune_threshold
from infer import predict
from links import calibrate_cuts, cut_maps
from measure import calibrate_regions
from train import digest, read_data, setup, write


def pack(output, splits):
    """Assign each parent GLB to one role. Each input is a capture.py output."""
    keys=("rgb","faces","normals","depth")
    lists={k:[] for k in (*keys,"source","group")}
    if len(splits)!=4:
        raise ValueError("expected four roles")
    parents={}
    seen=set()
    for role,paths in enumerate(splits):
        if not paths:
            raise ValueError("supply all four training roles")
        for path in paths:
            key=digest(path)
            if key in seen:
                raise ValueError("duplicate capture archive")
            seen.add(key)
            with np.load(path,allow_pickle=False) as part:
                identity=part["parent"]
                if identity.dtype!=np.uint8 or identity.shape!=(32,):
                    raise ValueError("expected a parent digest from capture.py")
                existing,group=parents.setdefault(identity.tobytes(),(role,len(parents)+1))
                if existing!=role:
                    raise ValueError("parent mesh crosses capture roles")
                n=len(part["rgb"])
                for k in keys:
                    if len(part[k])!=n:
                        raise ValueError("unaligned frame counts")
                    lists[k].append(part[k])
                lists["source"].append(np.full(n,role,np.uint8))
                lists["group"].append(np.full(n,group,np.int32))
    if output.exists():
        raise FileExistsError(output)
    with TemporaryDirectory(dir=output.parent) as stage:
        dst=Path(stage)/"training.npz"
        np.savez_compressed(dst,**{k:np.concatenate(x) for k,x in lists.items()})
        read_data(dst)
        dst.rename(output)


def calibrate(archive, runs, out, isolated=False, covering=False):
    """Calibrate a single completed run or a same-arm ensemble on validation only."""
    if out.exists():
        raise FileExistsError(out)
    setup("cpu",17)
    data=read_data(archive)
    valid=data["source"]==3
    x,y=data["rgb"][valid],data["faces"][valid]
    sha=digest(archive)
    del data
    cfgs=[json.loads((d/"run.json").read_text(encoding="utf8")) for d in runs]
    if not cfgs:
        raise ValueError("select at least one completed run")
    arm=cfgs[0]["config"]["arm"]
    members=[]
    nets=[]
    seeds=set()
    arch="tiny" if arm.startswith("tiny-") else "context"
    for folder,meta in zip(runs,cfgs):
        cfg=meta["config"]
        if ({k:v for k,v in cfg.items() if k!="seed"} !=
                {k:v for k,v in cfgs[0]["config"].items() if k!="seed"} or
                cfg["data"]!=sha or cfg["seed"] in seeds):
            raise ValueError("incompatible runs or duplicate seed")
        seeds.add(cfg["seed"])
        f=folder/"weights.pt"
        if digest(f)!=meta["weights"]:
            raise ValueError("weight digest mismatch")
        model=network(arch)
        model.load_state_dict(torch.load(f,map_location="cpu",weights_only=True))
        nets.append(model.eval())
        members.append(meta["weights"])
    if isolated or covering:
        if not arm.startswith("links-") or (isolated and covering):
            raise ValueError("select a single grouping objective for a directional model")
        objective="covering" if covering else "pq"
        choices=[]
        for augment in (False,True):
            prob=panels.maps(nets,x,y>0,augment)
            best,_=panels.calibrate(prob,y,augment,objective)
            choices.append((best,prob[:,0]))
        regions,p=max(choices,key=lambda item:item[0]["validation_"+objective])
    elif arm.startswith("links-"):
        p=cut_maps(nets,x,y>0)
        regions,_=calibrate_cuts(p[:,1:],y)
        p=p[:,0]
    else:
        p=predict(nets,x,y>0)
        regions,_=calibrate_regions(p,y)
    score,t=tune_threshold(p,boundaries(y))
    info=dict(architecture=arch,members=members,threshold=t,regions=regions,validation_f1=score)
    with TemporaryDirectory(dir=out.parent) as stage:
        dest=Path(stage)/"model"
        dest.mkdir()
        for i,d in enumerate(runs):
            shutil.copyfile(d/"weights.pt",dest/f"member-{i}.pt")
        write(dest/"model.json",info)
        dest.rename(out)
    return info


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cmd=cli.add_subparsers(dest="operation",required=True)
    packer=cmd.add_parser("pack")
    packer.add_argument("output",type=Path)
    keys=("plates","fixtures","machines","validation")
    for name in keys:
        packer.add_argument("--"+name,required=True,nargs="+",type=Path)
    fit=cmd.add_parser("calibrate")
    fit.add_argument("archive",type=Path)
    fit.add_argument("output",type=Path)
    fit.add_argument("runs",nargs="+",type=Path)
    group=fit.add_mutually_exclusive_group()
    group.add_argument("--isolated",action="store_true")
    group.add_argument("--covering",action="store_true")
    args=cli.parse_args()
    if args.operation=="pack":
        pack(args.output,[getattr(args,k) for k in keys])
    else:
        print(calibrate(args.archive,args.runs,args.output,args.isolated,args.covering))
