"""Run the public example through the entire local assembly path."""
from pathlib import Path
from tempfile import TemporaryDirectory
from assemble import build
from lamp import lamp
from motion import Rig
from diagnose import diagnose
from bake import bake

with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    model,checks=lamp()
    model.export(folder/"lamp")
    out=folder/"lamp-out"
    result=build(folder/"lamp.json",out,checks,steps=4,strict=True,preview=False)
    assert result["ok"] and len(result["poses"])==3
    assert result["bind"]["triangles"]>10000
    assert result["bind"]["mounts"]["via"]=={"Base":None,"Yoke":"Base","Head":"Yoke"}
    missing=checks["links"][1:]
    assert Rig.from_checks(out/"model.glb",checks).check_step({},0,missing)["unmounted"]==["Head","Yoke"]
    rig=Rig.from_checks(out/"model.glb",checks)
    for yaw in [-75,0,75]:
        for tilt in [-36,0,34]:
            op=dict(Yoke=dict(angle=yaw),Head=dict(axis=[0,1,0],angle=tilt))
            s=rig.check_step(op,1,checks["links"])
            assert not s["overlaps_mm3"] and not s["detached"]
    bake(out/"model.glb",folder/"static.glb")
    report=diagnose(folder/"static.glb")
    for p in report["primitives"]:
        assert not any(p[k] for k in ("invalid_normals","invalid_tangents","collapsed_uv",
                                      "thin_triangles","opposed_faces"))
print("PASS")
