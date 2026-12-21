from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from bake import bake
from parts import Assembly
from mesh import load,save
from solid import Solids
from studio import Scene
from motion import Rig

a=Assembly()
a.material("paint","2266aa")
a.material("metal","868686")
a.group("frame",[1,0,0])
a.block("body","paint",[0,0,0],[8,8,4],.2)
a.group("rotor",[1,0,5],"frame")
a.block("bar","paint",[3,0,5],[7,2,2],.1)
a.barrel("pin","metal",[1,0,5],[1,0,7],.65)
with TemporaryDirectory() as tmp:
    out=Path(tmp)
    a.export(out/"raw")
    Solids(out/"raw.glb").write(out/"source.glb")
    rig=Rig(out/"source.glb")
    op={"rotor":dict(angle=33,move=[1,2,3])}
    pair,_,_=rig.pose(op)
    save(out/"pose.glb",*pair)
    report=bake(out/"pose.glb",out/"static.glb")
    assert report==dict(triangles=rig.count,sections=2)
    doc,_=load(out/"static.glb")
    assert len(doc["meshes"])==len(doc["nodes"])==1
    before,after=Scene(pair),Scene(out/"static.glb")
    assert np.allclose(before.points.min(0),after.points.min(0))
    assert np.allclose(before.points.max(0),after.points.max(0))
    assert np.array_equal(before.render(size=(250,250)),after.render(size=(250,250)))
print("PASS")
