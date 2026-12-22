"""One local build and readback command for named ForgeMesh assemblies."""
import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile
from build_history import revision, write_json
from mesh import check, save
from motion import Rig
from solid import Solids
from studio import Scene


def build(recipe,destination,checks=None,steps=12,strict=False,preview=True,*,history=None):
    checks={} if checks is None else checks
    destination=Path(destination)
    check(not destination.exists(),"output directory already exists")
    root=destination.parent/"history" if history is None else Path(history)
    check(not root.resolve().is_relative_to(destination.resolve()),"history inside output")
    with revision(root,recipe,checks,steps=steps,strict=strict,preview=preview) as snapshot:
        return _build(snapshot,destination,checks,steps,strict,preview)


def _build(snapshot,destination,checks,steps,strict,preview):
    recipe=snapshot/"recipe.json"
    check(isinstance(steps,int) and steps>0,"positive steps required")
    face_sources=checks.get("face_sources",False)
    check(type(face_sources) is bool,"face_sources must be boolean")
    destination.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        work=Path(tmp)
        raw=work/"parts.glb"
        exe=Path(__file__).with_name("forge.exe")
        proc=subprocess.run([exe,recipe,raw],capture_output=True)
        if proc.returncode:
            failure=json.loads(proc.stdout)
            where=failure.get("where","")
            raise ValueError(where+": "+failure["error"] if where else failure["error"])
        out=work/"result"
        out.mkdir()
        model=out/"model.glb"
        groups=Solids(raw).write(model,checks.get("normal_angle_degrees",33),face_sources=face_sources)
        copyfile(model,snapshot/"model.glb")
        rig=Rig.from_checks(model,checks)
        links=checks.get("links",[])
        bind=rig.report(1,links)
        failures=[]
        for field in ("topology","enclosed_voids","overlaps_mm3"):
            if bind[field]:
                failures.append(field)
        if any(v!=1 for v in bind["components"].values()):
            failures.append("disconnected")
        if any(not pair["within"] for pair in bind["attachments"]):
            failures.append("attachments")
        if bind.get("mounts",{}).get("unmounted"):
            failures.append("unmounted")
        hidden=[name for g in groups.values() for name in g["no_surviving_faces"]]
        if strict and hidden:
            failures.append("no_surviving_faces")
        poses={}
        for name,ops in checks.get("poses",{}).items():
            check(0<len(name)<=80 and all(c.isalnum() or c in "_-" for c in name),
                  "invalid pose name")
            samples=rig.sweep(ops,steps,links)
            bad=[s for s in samples if s["overlaps_mm3"] or s["detached"]]
            poses[name]=dict(samples=len(samples),violations=bad)
            if bad:
                failures.append("pose_"+name)
                poses[name]["transition"]=rig.refine_failure(ops,samples,links)
            else:
                pair,_,_=rig.pose(ops)
                save(out/("pose_"+name+".glb"),*pair)
        result=dict(ok=not failures,failures=failures,bind=bind,
                    groups=groups,poses=poses,no_surviving_faces=hidden)
        write_json(snapshot/"report.json",result)
        if failures:
            return result
        if preview:
            Scene(model).render(aa=2,rays=6).save(out/"preview.png")
        (out/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
        out.rename(destination)
        return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--checks",type=Path)
    parser.add_argument("--steps",type=int,default=12)
    parser.add_argument("--strict",action="store_true",help="also reject fully hidden inputs")
    parser.add_argument("--no-preview",action="store_true")
    args=parser.parse_args()
    try:
        spec=json.loads(args.checks.read_text(encoding="utf-8-sig")) if args.checks else {}
        result=build(args.recipe,args.destination,spec,args.steps,args.strict,not args.no_preview)
    except (ValueError,OSError,KeyError,TypeError,RuntimeError,AttributeError) as e:
        result=dict(ok=False,error=str(e))
    print(json.dumps(result,allow_nan=False))
    raise SystemExit(0 if result["ok"] else 1)
