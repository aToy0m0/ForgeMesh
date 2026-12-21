from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from motion import Rig,inspect_pose,world
from parts import Assembly
from solid import Solids
from swept import trace

a=Assembly()
a.material("alloy","918874")
a.group("fixed",[0,0,0])
a.block("base","alloy",[-1,0,0],[1,1,1])
a.group("sleeve",[0,0,0],"fixed")
a.barrel("tube","alloy",[0,0,0],[7,0,0],.65,.05,40,.45)
a.group("slide",[10,0,0],"fixed")
a.block("stop","alloy",[11,0,0],[1,1,1])
a.group("rod",[10,0,0],"slide")
a.barrel("bar","alloy",[10,0,0],[4,0,0],.4,.05,40)
with TemporaryDirectory() as tmp:
    path=Path(tmp)
    a.export(path/"raw")
    Solids(path/"raw.glb").write(path/"built.glb")
    specs=[dict(sleeve="sleeve",rod="rod",axis=[0,1,0],range_cm=[9,12])]
    r=Rig(path/"built.glb",struts=specs)
    travel={}
    pair,bodies,_=r.pose(dict(slide=dict(move=[0,0,4])),travel)
    assert not inspect_pose(bodies)["overlaps_mm3"]
    assert trace(r,{"slide":{"move":[0,0,4]}})["ok"]
    length=np.sqrt(116)
    assert np.isclose(travel["sleeve"],length)
    for i,v,ix in world(*pair):
        name=r.doc["nodes"][i]["name"]
        if name in ("sleeve","rod"):
            # Symmetric cylinders have their vertex mean at the shaft center.
            center=v.mean(0)*100
            expected=3.5 if name=="sleeve" else length-3.
            assert np.allclose(center,expected*np.array([10,4,0])/length,atol=1.e-5)
    for op in [dict(slide=dict(move=[0,0,11])),dict(slide=dict(move=[0,1,0])),
               dict(rod=dict(angle=3))]:
        try:
            r.pose(op)
            raise AssertionError("expected rejection")
        except ValueError:
            pass
print("PASS")
