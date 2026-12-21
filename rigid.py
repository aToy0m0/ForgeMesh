"""Export one pivot-local mesh per rigid group and sampled Unreal transforms."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bake import bake_scene
from compare import transforms
from mesh import check
from motion import Rig,fraction


def unreal_trs(node):
    # glTF Y-up meters -> Unreal Z-up centimeters. The basis swap
    # reverses handedness, so the rotation axis also changes sign.
    x,y,z=node["translation"]
    a,b,c,d=node.get("rotation",[0,0,0,1])
    return [100*x,100*z,100*y,-a,-c,-b,d]


def export_rigid(source,destination,checks=None,steps=24):
    checks={} if checks is None else checks
    rig=Rig.from_checks(source,checks)
    doc=rig.doc
    links=checks.get("links",[])
    check(isinstance(steps,int) and steps>0,"expected positive intervals")
    destination=Path(destination)
    check(not destination.exists(),"output directory already exists")
    bind=rig.report(1,links)
    check(not any(bind[k] for k in ("topology","enclosed_voids","overlaps_mm3")) and
          all(x==1 for x in rig.parts.values()) and all(x["within"] for x in bind["attachments"]),
          "unresolved assembly issues, inspect the bind pose")
    check(not bind.get("mounts",{}).get("unmounted"),"unmounted groups, inspect the anchor links")
    order=[i for i,m in transforms(doc)]
    check(len(order)==len(rig.bodies) and len(order)<=9999,"each group must have a mesh")
    def frame(scene):
        return [unreal_trs(scene["nodes"][i]) for i in order]
    poses={}
    for key,ops in checks.get("poses",{}).items():
        samples=rig.sweep(ops,steps,links)
        check(all(not s["overlaps_mm3"] and not s["detached"] for s in samples),
              "failed motion checks for "+key)
        poses[key]=[frame(rig.pose(fraction(ops,s["fraction"]))[0][0]) for s in samples]
    parts=[]
    indices={}
    destination.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        stage=Path(tmp)/"stage"
        stage.mkdir()
        for index,i in enumerate(order):
            node=doc["nodes"][i]
            name=node["name"]
            local=dict(name=name,translation=[0,0,0],mesh=node["mesh"])
            single=dict(doc,nodes=[local],scene=0,scenes=[dict(nodes=[0])])
            label=f"SM_Part_{index:04d}"
            stats=bake_scene(single,rig.data,stage/(label+".glb"),label)
            parts.append(dict(name=name,parent=indices.get(rig.parents[name]),**stats))
            indices[name]=index
        manifest=dict(format="ForgeMesh-rigid-1",parts=parts,rest=frame(doc),poses=poses)
        (stage/"rig.json").write_text(json.dumps(manifest,allow_nan=False,indent=2),encoding="utf-8")
        stage.rename(destination)
    return dict(parts=len(parts),triangles=rig.count,poses=len(poses),steps=steps)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("--checks",type=Path)
    p.add_argument("--steps",type=int,default=24)
    args=p.parse_args()
    spec=json.loads(args.checks.read_text(encoding="utf-8-sig")) if args.checks else {}
    print(json.dumps(export_rigid(args.source,args.destination,spec,args.steps)))
