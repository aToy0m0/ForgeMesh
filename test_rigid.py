"""Check local pivots, handedness and unsafe paths without loading the editor."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from compare import world
from mesh import load
from parts import Assembly
from rigid import export_rigid
from solid import Solids
from ue_rig import read_rig

a=Assembly()
a.material("paint","657083")
a.group("base",[10,5,0])
a.block("base","paint",[10,5,0],[14,4,4])
a.group("arm",[13,5,4],"base")
a.block("arm","paint",[18,5,4],[12,2,2])
with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    a.export(folder/"parts")
    src=folder/"model.glb"
    Solids(folder/"parts.glb").write(src)
    bad=dict(poses=dict(bad=dict(arm=dict(axis=[0,1,0],angle=180))))
    out=folder/"rig"
    try:
        export_rigid(src,out,bad,2)
        raise AssertionError("accepted interference")
    except ValueError:
        assert not out.exists()
    checks=dict(poses=dict(rotate=dict(arm=dict(angle=90))))
    report=export_rigid(src,out,checks,2)
    data=read_rig(out)
    assert report["parts"]==2 and [p["parent"] for p in data["parts"]]==[None,0]
    assert np.allclose(data["rest"][0][:3],[10,-5,0])
    assert np.allclose(data["rest"][1][:3],[3,0,4])
    q=2**-.5
    assert np.allclose(data["poses"]["rotate"][-1][1][3:],[0,0,-q,q])
    verts=np.vstack([v for _,v,_ in world(*load(out/"SM_Part_0001.glb"))])
    assert np.allclose(verts.min(0),[-.01,-.01,-.01])
    assert np.allclose(verts.max(0),[.11,.01,.01])
    for change in ("overwrite","cycle","missing frame"):
        try:
            if change=="overwrite":
                export_rigid(src,out,checks)
            else:
                data["parts"][1]["parent"]=1 if change=="cycle" else 0
                if change=="missing frame":
                    data["rest"].pop()
                (out/"rig.json").write_text(json.dumps(data),encoding="utf-8")
                read_rig(out)
            raise AssertionError("accepted "+change)
        except ValueError:
            pass
print("PASS")
