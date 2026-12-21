from pathlib import Path
from tempfile import TemporaryDirectory

from alloy import finish_rig
from mesh import load
from parts import Assembly
from rigid import export_rigid
from solid import Solids
from ue_rig import read_rig

a = Assembly()
a.material("paint","367287")
a.material("trim","818892")
a.group("base",[10,5,0])
a.block("base","paint",[10,5,0],[14,4,4])
a.group("arm",[13,5,4],"base")
a.block("arm","trim",[18,5,4],[12,2,2])
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    a.export(root/"parts")
    src = root/"model.glb"
    Solids(root/"parts.glb").write(src)
    rig, dest = root/"rig",root/"coated"
    checks = dict(poses=dict(rotate=dict(arm=dict(angle=90))))
    export_rigid(src,rig,checks,2)
    for bad in ({"typo":{}},{"paint":{"metal":2}},{}):
        try:
            finish_rig(rig,dest,bad,32)
        except ValueError:
            assert not dest.exists()
            continue
        raise AssertionError(bad)
    recipe = dict(paint={"preset":"steel"})
    report = finish_rig(rig,dest,recipe,64)
    assert report==dict(parts=2,changed=1,materials=1,patterns=["brushed"])
    assert read_rig(dest)==read_rig(rig)
    assert (rig/"SM_Part_0001.glb").read_bytes()==(dest/"SM_Part_0001.glb").read_bytes()
    assert len(load(dest/"SM_Part_0000.glb")[0]["images"])==3
    try:
        finish_rig(rig,dest,recipe,64)
    except ValueError:
        pass
    else:
        raise AssertionError("replaced rig")
print("PASS shared surface recipe, unchanged keys and partial coverage")
