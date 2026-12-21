from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from motion import Rig,inspect_pose,save,world,load
from parts import Assembly,X,Y,Z
from solid import Solids

a=Assembly()
a.material("frame","848580")
a.group("base")
a.block("chassis","frame",[0,0,0],[12,4,4])
a.group("crank",[3,0,4],"base")
a.block("beam","frame",[8,0,4],[12,2,2])
a.group("pin",[13,0,4],"crank")
a.barrel("stub","frame",[13,1,4],[13,3,4],.5)
with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    a.export(folder/"raw")
    Solids(folder/"raw.glb").write(folder/"part.glb")
    rig=Rig(folder/"part.glb")
    assert not rig.issues
    assert not rig.report()["overlaps_mm3"]
    pair,models,static=rig.pose({"crank":{"axis":[0,1,0],"angle":90}})
    assert static=={"base"}
    assert ["base","crank"]==inspect_pose(models)["overlaps_mm3"][0][:2]
    sweep=rig.sweep({"crank":{"axis":[0,1,0],"angle":180}},2,
                    [["crank","pin",1]])
    assert [bool(p["overlaps_mm3"]) for p in sweep]==[False,True,False]
    assert not any(p["detached"] for p in sweep)
    moved=rig.sweep({"pin":{"move":[0,3,0]}},2,[["crank","pin",16]])
    assert [bool(p["detached"]) for p in moved]==[False,False,True]
    limits=dict(crank=dict(type="hinge",axis=[0,1,0],range=[-10,35]),
                pin=dict(type="slide",axis=[0,1,0],range=[0,3]))
    locked=Rig(folder/"part.glb",limits=limits)
    locked.pose({"crank":{"axis":[0,-1,0],"angle":-35},"pin":{"move":[0,3,0]}})
    for op in [{"crank":{"angle":2}},{"crank":{"axis":[0,1,0],"angle":40}},
               {"pin":{"move":[1,1,0]}},{"pin":{"move":[0,-1,0]}},{"base":{"angle":1}}]:
        try:
            locked.pose(op)
            raise AssertionError("accepted invalid motion")
        except ValueError:
            pass
    save(folder/"posed.glb",*pair)
    for i,v,ix in world(*load(folder/"posed.glb")):
        name=rig.doc["nodes"][i]["name"]
        ref=np.r_[v.min(0),v.max(0)]
        assert np.allclose(models[name].bounding_box(),ref,atol=1e-6)
print("PASS")
