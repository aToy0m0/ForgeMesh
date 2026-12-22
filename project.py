"""Build a checked assembly, review pages and Unreal assets in one new directory."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from assemble import build
from bake import bake
from diagnose import diagnose
from lamp import lamp
from mesh import check
from motion import Rig
from overlay import overlay
from present import present
from rigid import export_rigid
from swept import evaluate


def record(path,report):
    path.write_text(json.dumps(report,allow_nan=False,indent=2),encoding="utf-8")


def package(destination,*,recipe=None,checks=None,name="Assembly",steps=24,
            language="en",views=None,sheet=None,clearance=None,axes=False):
    """No user-supplied sources are copied. A supplied sheet is embedded in the page."""
    destination=Path(destination)
    check(not destination.exists(),"output directory already exists")
    check(name.isascii() and name.replace("_","").isalnum() and len(name)<=60,
          "expected an asset name of 1 to 60 ASCII letters, digits or underscores")
    check(1<=steps<=360,"expected 1 to 360 intervals")
    check(sheet is None or views is not None,"a sheet requires calibrated views")
    check((recipe is None)==(checks is None),"supply both recipe and checks or use the lamp")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        folder=Path(tmp)/"stage"
        folder.mkdir()
        if recipe is None:
            sample,spec=lamp()
            recipe=folder/"recipe.json"
            record(recipe,sample.definition())
            record(folder/"checks.json",spec)
        else:
            spec=json.loads(Path(checks).read_text(encoding="utf-8-sig"))
        parts=folder/"assembly"
        assembly=build(recipe,parts,spec,steps,strict=True,history=destination.parent/"history")
        if not assembly["ok"]:
            return dict(ok=False,stage="assembly",report=assembly)
        source=parts/"model.glb"
        stats=dict(ok=True,name=name,groups=len(assembly["bind"]["components"]),steps=steps)
        if clearance is not None:
            result=evaluate(source,spec,clearance)
            if not result["ok"]:
                return dict(ok=False,stage="clearance",report=result)
            record(folder/"clearance.json",result)
            stats["clearance_mm"]=clearance
        mesh="SM_"+name
        static=folder/(mesh+".glb")
        stats["static"]=bake(source,static,mesh)
        final=Rig(static)
        audit=diagnose(static)
        audit.update(topology=final.issues,enclosed_voids=final.inner,components=final.parts)
        broken=any(p[k] for p in audit["primitives"] for k in
                   ("invalid_normals","invalid_tangents","collapsed_uv","opposed_faces","thin_triangles"))
        if (broken or final.issues or final.inner or final.count!=assembly["bind"]["triangles"]
                or sum(final.parts.values())!=stats["groups"]
                or any(n["problem_edges"] or n["pinched_vertices"] or n["duplicate_faces"]
                       for n in audit["nodes"].values())):
            return dict(ok=False,stage="static",report=audit)
        record(folder/"static-audit.json",audit)
        stats["rig"]=export_rigid(source,folder/"rig",spec,steps)
        joints=spec.get("limits",{}) if axes else ()
        stats["viewer"]=present(source,folder/"review.html",spec,steps,language,name,joints)
        if stats["viewer"]["flagged_steps"]:
            return dict(ok=False,stage="viewer",report=stats["viewer"])
        if views is not None:
            stats["views"]=overlay(source,views,folder/"alignment.html",sheet,language,name)
        record(folder/"summary.json",stats)
        folder.rename(destination)
    return stats


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination",type=Path)
    src=p.add_mutually_exclusive_group(required=True)
    src.add_argument("--lamp",action="store_true",help="include the editable inspection lamp example")
    src.add_argument("--recipe",type=Path)
    p.add_argument("--checks",type=Path)
    p.add_argument("--name",help="asset name without the SM_ prefix")
    p.add_argument("--steps",type=int,default=24)
    p.add_argument("--language",choices=["en","ja"],default="en")
    p.add_argument("--views",type=Path)
    p.add_argument("--sheet",type=Path,help="embed this entire sheet for comparison")
    p.add_argument("--clearance",type=float,help="also check between poses at this minimum gap in mm")
    p.add_argument("--axes",action="store_true",help="include individual joint trials in the viewer")
    args=vars(p.parse_args())
    sample=args.pop("lamp")
    args["name"]=args["name"] or ("Lamp" if sample else "Assembly")
    try:
        result=package(**args)
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,AttributeError,IndexError) as e:
        result=dict(ok=False,error=str(e))
    print(json.dumps(result,allow_nan=False))
    raise SystemExit(0 if result["ok"] else 1)
