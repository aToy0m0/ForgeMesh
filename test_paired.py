from pathlib import Path
from tempfile import TemporaryDirectory

from paired import sample_pair
from parts import Assembly
from solid import Solids

a=Assembly()
a.material("steel","838991")
a.group("base")
a.block("stop","steel",[-7,0,0],[1,1,1])
a.group("rail",[0,2,0],"base")
a.block("shoe","steel",[0,2,0],[.8,.8,.8])
a.group("carriage",[2,0,0],"base")
a.block("tab","steel",[2,0,0],[.8,.8,.8])
a.group("dial",[0,0,8],"base")
a.block("key","steel",[1,0,8],[1,1,1])
a.group("shutter",[0,0,0],"base")
a.block("tip","steel",[0,7,0],[1,1,1])
spec=dict(limits=dict(rail=dict(type="slide",axis=[3,0,0],range=[0,4]),
                      carriage=dict(type="slide",axis=[0,1,0],range=[0,4]),
                      dial=dict(type="hinge",axis=[0,1,0],range=[-30,120])),
          followers=dict(shutter=dict(source="dial",axis=[0,0,1],ratio=2)))
with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    a.export(folder/"raw")
    src=folder/"model.glb"
    Solids(folder/"raw.glb").write(src)
    result=sample_pair(src,spec,"rail","carriage",(2,2))
    # Both single-axis paths and all four corners pass. The center collides.
    assert result["samples"]==9 and not result["ok"]
    hit,=result["violations"]
    assert hit["values"]==dict(rail=2,carriage=2)
    assert len(hit["overlaps_mm3"])==1 and hit["overlap_bounds"]
    assert result["axes"]["rail"]["unit"]=="cm"
    turn=sample_pair(src,spec,"dial","carriage",(2,1))
    assert turn["samples"]==8
    assert turn["axes"]["dial"]==dict(unit="deg",values=[-30,0,45,120])
    assert len(turn["violations"])==2
    assert all(row["values"]["dial"]==45 and "shutter" in row["overlaps_mm3"][0]
               for row in turn["violations"])
    limited=dict(spec,links=[["base","rail",80]])
    safe=sample_pair(src,dict(spec,followers={}),"dial","rail",(1,1))
    assert safe["ok"] and safe["samples"]==6
    loose=sample_pair(src,limited,"dial","rail",(1,1))
    assert not loose["ok"] and all(row["detached"] for row in loose["violations"])
    for b,steps in [("rail",(2,3)),("shutter",(2,2)),("base",(1,1)),
                    ("carriage",(False,1)),("dial",(0,3)),("dial",(3,361))]:
        try:
            sample_pair(src,spec,"rail",b,steps)
        except ValueError:
            continue
        raise AssertionError("invalid grid accepted")
print("PASS")
