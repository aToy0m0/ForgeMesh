"""Sample two independent joints together, including bind and travel limits."""
import argparse
import json
from pathlib import Path

import numpy as np

from mesh import check
from motion import Rig, joint_operation


def sample_pair(source,checks,first,second,intervals=(8,8)):
    """A Cartesian sample grid. Other drivers stay at bind and followers remain active."""
    check(first!=second,"expected two different joints")
    check(len(intervals)==2 and all(type(n) is int and 1<=n<=360 for n in intervals),
          "expected two interval counts from 1 to 360")
    rig=Rig.from_checks(source,checks,inspect=False)
    limits=checks.get("limits",{})
    axes={}
    for key,steps in zip((first,second),intervals):
        check(key in limits and key not in rig.driven and key not in rig.followers,
              "expected an independent joint")
        item=limits[key]
        low,high=item["range"]
        check(low<high,"expected a nonzero travel range")
        values=np.linspace(low,high,steps+1)
        # A symmetric range can accumulate a tiny roundoff at its midpoint.
        for i in range(1,steps):
            if abs(values[i])<max(-low,high)*1e-12:
                values[i]=0.
        axes[key]=dict(unit="deg" if item["type"]=="hinge" else "cm",
                       values=sorted(set(values.tolist()+[0.])))
    violations=[]
    samples=0
    for u in axes[first]["values"]:
        for v in axes[second]["values"]:
            operations={first:joint_operation(limits[first],u),second:joint_operation(limits[second],v)}
            row=rig.check_step(operations,1,checks.get("links",()))
            samples+=1
            if row["overlaps_mm3"] or row["detached"] or row.get("unmounted"):
                violations.append(dict(values={first:u,second:v},overlaps_mm3=row["overlaps_mm3"],
                    overlap_bounds=row["overlap_bounds"],detached=row["detached"],
                    unmounted=row.get("unmounted",[])))
    return dict(ok=not violations,axes=axes,samples=samples,violations=violations)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("checks",type=Path)
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("report",type=Path)
    parser.add_argument("--intervals",nargs=2,type=int,default=[8,8])
    args=parser.parse_args()
    check(not args.report.exists(),"report already exists")
    spec=json.loads(args.checks.read_text(encoding="utf-8-sig"))
    result=sample_pair(args.source,spec,args.first,args.second,args.intervals)
    with args.report.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
    print(json.dumps(dict(ok=result["ok"],samples=result["samples"],violations=len(result["violations"]))))
    raise SystemExit(0 if result["ok"] else 1)
