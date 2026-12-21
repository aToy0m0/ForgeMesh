"""Regression cases for finished GLB shells, hidden inputs and floating parts."""
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from motion import Rig, check_attachments
from solid import Solids
from parts import Assembly, X

a=Assembly()
a.material("base","2988bb")
a.material("cut","43444a")
a.group("case")
a.block("body","base",[0,0,0],[4,4,4])
a.block("CUT_pocket","cut",[0,0,0],[2,1,1])
a.block("hidden","base",[0,0,0],[.5,.5,.5])
a.group("bushing",[5,0,0],"case")
a.barrel("sleeve","base",3*X,7*X,1,.1,32,.4)
with TemporaryDirectory() as tmp:
    out=Path(tmp)
    a.export(out/"raw")
    m=Solids(out/"raw.glb")
    metrics=m.write(out/"part.glb")
    assert metrics["case"]["no_surviving_faces"]==["case_hidden"]
    r=Rig(out/"part.glb")
    result=r.report(1,[["case","bushing",10.5]])
    assert not result["topology"] and not result["overlaps_mm3"]
    assert result["components"]=={"case":1,"bushing":1}
    assert list(result["enclosed_voids"])==["case"]
    cavity=result["enclosed_voids"]["case"][0]
    assert np.isclose(cavity["volume_mm3"],2000)
    assert result["attachments"][0]["within"]
    _,moved,_=r.pose({"bushing":dict(move=[3,0,0])})
    gap=check_attachments(moved,[["case","bushing",10.5]])[0]
    assert not gap["within"] and np.isclose(gap["gap_mm"],40)
    assert check_attachments(moved,[["case","bushing",37,42]])[0]["within"]
    assert not check_attachments(moved,[["case","bushing",41,42]])[0]["within"]
    try:
        check_attachments(moved,[["case","bushing",42,41]])
        raise AssertionError("accepted reversed gap limits")
    except ValueError:
        pass
print("PASS")
