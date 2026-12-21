from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
import numpy as np
from mesh import save
from motion import Rig
from parts import Assembly
from slice_mesh import measure,path,cut
from solid import Solids

# 4 x 6 x 8 cm solid and a second group that crosses its right-hand side.
m=Assembly()
m.material("alloy","375458")
m.group("Plate")
m.block("body","alloy",[5,6,7],[4,6,8])
m.block("CUT_pocket","alloy",[5,6,7],[2,2,2])
m.group("Slide",[7,6,7],"Plate")
m.block("block","alloy",[7,6,7],[2,2,2])

with TemporaryDirectory() as tmp:
    base=Path(tmp)
    source=base/"model.glb"
    m.export(base/"raw")
    Solids(base/"raw.glb").write(source)
    target=base/"cut.svg"
    r=measure(source,target,"y",6)
    assert r["plane"]=="XZ"
    assert np.allclose(r["bounds_cm"],[3,3,8,11])
    assert np.isclose(r["groups"]["Plate"]["area_mm2"],2800)
    assert r["groups"]["Plate"]["contours"]==2
    assert len(r["overlaps"])==1 and np.isclose(r["overlaps"][0]["area_mm2"],200)
    paths=ET.parse(target).findall("{*}path")
    assert len(paths)==3 and paths[-1].get("fill")=="#e33029"
    assert paths[0].get("fill-rule")=="evenodd"
    for axis,coord,area in [("x",5,4400),("y",6,2800),("z",7,2000)]:
        section=cut(source,axis,coord,["Plate"])["Plate"]
        assert np.isclose(section.area(),area)
        xml=path(section,"#fff","part</title><script/>")
        node=ET.fromstring(xml)
        assert node.find("script") is None
    r=measure(source,base/"crop.svg","y",6,bounds=[6.5,6.5,8,8])
    assert np.isclose(r["overlaps"][0]["area_mm2"],75)
    posed,_,_=Rig(source).pose({"Slide":dict(move=[3,0,0])})
    save(base/"motion.glb",*posed)
    r=measure(base/"motion.glb",base/"shift.svg","y",6)
    assert not r["overlaps"] and np.isclose(r["bounds_cm"][2],11)
    for where,groups,rect in [(20,[],None),(6,["Missing"],None),(6,[],[1,1,1,2])]:
        try:
            measure(source,base/"reject.svg","y",where,groups,rect)
            raise AssertionError("invalid section accepted")
        except ValueError:
            assert not (base/"reject.svg").exists()
    try:
        measure(source,target,"x",5)
        raise AssertionError("overwrote an existing section")
    except ValueError:
        pass
print("PASS")
