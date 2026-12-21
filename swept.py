"""Adaptively check inter-part surface clearance along a rigid pose path."""
import argparse
import itertools
import json
import math
from pathlib import Path

import numpy as np

from mesh import check
from motion import Rig, fraction

# Keep an extra 0.1 micrometer margin in the meter-based distance comparisons.
PAD=1.e-7


class Travel:
    """Bound the displacement of any point after stripping shared rigid transforms."""
    def __init__(self,rig,ops):
        ops=rig.coupled_ops(ops)
        self.rig=rig
        self.angles={}
        self.shifts={}
        self.radii={}
        self.parents={}
        for name,parent in rig.parents.items():
            op=ops.get(name,{})
            self.angles[name]=abs(math.radians(float(op.get("angle",0))))
            self.shifts[name]=float(np.linalg.norm(op.get("move",[0,0,0])))/100
            self.parents[name]=self.parents.get(parent,set())|{name}
        for name,body in rig.bodies.items():
            box=np.array(body.bounding_box()).reshape(2,3)
            extent=np.max(abs(box-rig.origins[name]),axis=0)
            self.radii[name]=float(np.linalg.norm(extent))
        self.drive={}
        for name,(peer,*_) in rig.driven.items():
            # Both endpoint origins follow ordinary joints, before aiming the leaves.
            speed=self.rate(name,peer,0)+self.rate(peer,name,0)
            omega=sum(self.angles[k] for k in self.parents[name]-self.parents[peer])
            self.drive[name]=speed,omega

    def rate(self,name,peer,radius):
        """Distance per unit fraction. Radius zero tracks the pivot itself."""
        distance=0.
        while name is not None and name not in self.parents[peer]:
            distance+=self.shifts[name]+self.angles[name]*radius
            parent=self.rig.parents[name]
            if parent is None:
                break
            offset=self.rig.origins[name]-self.rig.origins[parent]
            radius+=float(np.linalg.norm(offset))+self.shifts[name]
            name=parent
        return distance

    def driven(self,travel,half):
        # A driven leaf turns by the argument of the projected endpoint vector.
        # Bound its angular excursion by the tangent cone of a displacement ball.
        reach={}
        for name,(speed,omega) in self.drive.items():
            length=travel[name]*.01
            radius=(speed+omega*(length+PAD))*half
            # _follow checks planarity at the midpoint. Also allow for rounding.
            projected=length*(1-1.e-9)-PAD
            angle=math.asin(radius/projected) if radius<projected else math.pi
            reach[name]=angle*self.radii.get(name,0.)
        return reach


def bounded_gap(a,b,cap):
    """Reject separated boxes. Start short to avoid enumerating distant faces."""
    low=0.
    x,y=a.bounding_box(),b.bounding_box()
    for i in range(3):
        low+=max(0.,x[i]-y[i+3],y[i]-x[i+3])**2
    low=math.sqrt(low)
    if low>=cap:
        return cap
    radius=min(cap,low+.004)
    while True:
        gap=a.min_gap(b,radius)
        check(math.isfinite(gap) and gap>=0,"invalid gap")
        if gap<radius or radius>=cap:
            return gap
        radius=min(cap,radius*4)


def trace(rig,ops,minimum_mm=.05,depth=14):
    """Return a conservative clearance verdict for one path from a valid bind pose."""
    check(isinstance(depth,int) and 0<=depth<=20,"expected depth from 0 to 20")
    check(math.isfinite(minimum_mm) and minimum_mm>=0,"invalid minimum clearance")
    rig.placements(ops)
    travel=Travel(rig,ops)
    pairs={}
    for a,b in itertools.combinations(rig.bodies,2):
        pairs[a,b]=travel.rate(a,b,travel.radii[a])+travel.rate(b,a,travel.radii[b])
    limit=minimum_mm/1000
    hits={}
    unresolved={}
    intervals=probes=0
    deepest=0

    def visit(lo,hi,level,active):
        nonlocal intervals,probes,deepest
        mid=(lo+hi)/2
        half=(hi-lo)/2
        lengths={}
        matrices=rig.placements(fraction(ops,mid),lengths)
        driven=travel.driven(lengths,half)
        bodies={}
        intervals+=1
        deepest=max(deepest,level)
        pending=[]
        for pair in active:
            if pair in hits:
                continue
            a,b=pair
            bound=pairs[pair]*half+driven.get(a,0.)+driven.get(b,0.)
            cap=limit+bound+2*PAD
            for k in pair:
                if k not in bodies:
                    bodies[k]=rig.bodies[k].transform(matrices[k][:3].copy())
            probes+=1
            gap=bounded_gap(bodies[a],bodies[b],cap)
            if gap>limit+bound+PAD:
                continue
            if gap<=limit+PAD:
                hits[pair]=dict(pair=list(pair),fraction=mid,gap_mm=gap*1000)
                unresolved.pop(pair,None)
            elif level==depth:
                row=unresolved.setdefault(pair,dict(pair=list(pair),first=[lo,hi],count=0))
                row["count"]+=1
            else:
                pending.append(pair)
        if pending:
            visit(lo,mid,level+1,pending)
            if any(p not in hits for p in pending):
                visit(mid,hi,level+1,pending)

    visit(0.,1.,0,pairs)
    return dict(ok=not hits and not unresolved,pairs=len(pairs),intervals=intervals,
                probes=probes,deepest=deepest,contacts=list(hits.values()),
                unresolved=list(unresolved.values()))


def evaluate(source,checks,minimum_mm=.05,depth=14):
    rig=Rig.from_checks(source,checks)
    check(checks.get("poses"),"at least one named pose required")
    bind=rig.report(max(.001,minimum_mm+PAD*1000),checks.get("links",()))
    check(not any(bind[k] for k in ("topology","enclosed_voids","overlaps_mm3"))
          and all(n==1 for n in rig.parts.values()),"invalid bind solids")
    check(all(p["within"] for p in bind["attachments"]),"invalid bind attachments")
    check(not bind.get("mounts",{}).get("unmounted"),"unmounted groups, inspect the anchor links")
    paths={k:trace(rig,ops,minimum_mm,depth) for k,ops in checks["poses"].items()}
    return dict(ok=all(p["ok"] for p in paths.values()),minimum_mm=minimum_mm,
                margin_mm=round(PAD*1000,8),depth=depth,paths=paths)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("--checks",required=True,type=Path)
    p.add_argument("--mm",type=float,default=.05,help="minimum inter-part clearance")
    p.add_argument("--depth",type=int,default=14,help="maximum midpoint subdivision depth")
    args=p.parse_args()
    try:
        spec=json.loads(args.checks.read_text(encoding="utf-8-sig"))
        result=evaluate(args.source,spec,args.mm,args.depth)
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,AttributeError) as e:
        result=dict(ok=False,error=str(e))
    print(json.dumps(result,allow_nan=False))
    raise SystemExit(0 if result["ok"] else 1)
