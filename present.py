"""Build an offline WebGL inspection page for a finished ForgeMesh GLB."""
import argparse
import base64
import io
import json
from pathlib import Path

import numpy as np

from compare import transforms
from mesh import array,check
from motion import Rig,fraction
from studio import Scene


def packed(rig):
    """Send only geometry and selected material factors to the browser."""
    binary=bytearray()
    doc=rig.doc
    items=[]
    for i,node in enumerate(doc["nodes"]):
        if "mesh" not in node:
            continue
        for p in doc["meshes"][node["mesh"]]["primitives"]:
            def read(k):
                return array(doc,rig.data,p["attributes"][k])
            v=np.column_stack((read("POSITION"),read("NORMAL"))).astype("<f4")
            ix=array(doc,rig.data,p["indices"]).astype("<u4")
            material=doc["materials"][p["material"]]
            color=material["pbrMetallicRoughness"]
            items.append(dict(node=i,start=len(binary),vertices=len(v),count=ix.size,
                rgb=color["baseColorFactor"][:3],metal=color.get("metallicFactor",1),
                rough=color.get("roughnessFactor",1),emission=material.get("emissiveFactor",[0,0,0])))
            binary.extend(v.tobytes())
            binary.extend(ix.tobytes())
    return items,base64.b64encode(binary).decode("ascii")


def frame_matrices(doc):
    result=[None]*len(doc["nodes"])
    for i,m in transforms(doc):
        result[i]=m.T.ravel().tolist()
    return result


def frames(rig,ops,steps,links):
    samples=rig.sweep(ops,steps,links)
    for row in samples:
        (doc,_),_,_=rig.pose(fraction(ops,row["fraction"]))
        row["matrices"]=frame_matrices(doc)
        del row["near_mm"]
    return samples


def axis_trials(checks,axes):
    limits=checks.get("limits",{})
    for name in axes:
        check(name in limits,"missing limit for "+name)
        item=limits[name]
        axis=np.array(item["axis"],float)
        for bound in item["range"]:
            if not bound:
                continue
            if item["type"]=="hinge":
                op=dict(axis=item["axis"],angle=bound)
                unit="°"
            else:
                op=dict(move=(axis*bound/np.linalg.norm(axis)).tolist())
                unit=" cm"
            yield f"{name}  {bound:+g}{unit}",name,{name:op}


def present(source,destination,checks=None,steps=16,language="en",title=None,axes=()):
    source,destination=Path(source),Path(destination)
    check(language in ("en","ja") and 1<=steps<=360,"invalid language or intervals")
    check(destination.suffix.lower()==".html" and not destination.exists(),"need a new HTML file")
    checks={} if checks is None else checks
    rig=Rig.from_checks(source,checks)
    links=checks.get("links",[])
    report=rig.report(1,links)
    poses=[dict(name=key,frames=frames(rig,ops,steps,links))
           for key,ops in checks.get("poses",{}).items()]
    for label,group,ops in axis_trials(checks,axes):
        poses.append(dict(name=label,joint=group,frames=frames(rig,ops,steps,links)))
    rest=poses[0]["frames"][0] if poses else frames(rig,{},1,links)[0]
    return save_view(rig,destination,checks,language,title or source.stem,poses,rest,report)


def save_view(rig,destination,checks,language,title,poses,rest,report,preview=None,bounds=None):
    parts,data=packed(rig)
    links=checks.get("links",[])
    image=io.BytesIO()
    Scene(preview or (rig.doc,rig.data)).render(size=(800,720),ground=True,aa=1,rays=3).save(image,"PNG")
    issues=set(report["topology"])|set(report["enclosed_voids"])
    issues.update(n for n,c in rig.parts.items() if c!=1)
    payload=dict(title=title,lang=language,bounds=bounds,triangles=rig.count,
                 nodes=[n["name"] for n in rig.doc["nodes"]],limits=checks.get("limits",{}),
                 links=links,sleeves=[s["sleeve"] for s in checks.get("struts",[])],
                 parts=parts,binary=data,poses=poses,rest=rest,issues=sorted(issues),
                 preview=base64.b64encode(image.getvalue()).decode("ascii"))
    # Keep all variable text in a non-executable JSON block.
    encoded=json.dumps(payload,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    page=Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    code=Path(__file__).with_name("viewer.js").read_text(encoding="utf-8")
    page=page.replace("__VIEWER__",code).replace("__MODEL__",encoded)
    destination.parent.mkdir(exist_ok=True,parents=True)
    with destination.open("x",encoding="utf-8") as f:
        f.write(page)
    flagged={p["name"]:[row["step"] for row in p["frames"]
             if row["overlaps_mm3"] or row["detached"] or row.get("unmounted")] for p in poses}
    return dict(groups=len(rig.bodies),triangles=rig.count,poses=len(poses),
                frames=sum(len(p["frames"]) for p in poses),
                flagged_steps={k:v for k,v in flagged.items() if v})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--checks",type=Path)
    parser.add_argument("--steps",type=int,default=16)
    parser.add_argument("--language",choices=["en","ja"],default="en")
    parser.add_argument("--title")
    parser.add_argument("--axes",nargs="*",help="also sample these joints, or all declared limits")
    args=parser.parse_args()
    spec=json.loads(args.checks.read_text(encoding="utf-8-sig")) if args.checks else {}
    axes=spec.get("limits",{}) if args.axes==[] else args.axes or ()
    print(json.dumps(present(args.source,args.destination,spec,args.steps,args.language,args.title,axes)))
