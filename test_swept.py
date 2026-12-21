from pathlib import Path
from tempfile import TemporaryDirectory

from parts import Assembly
from solid import Solids
from motion import Rig
from swept import evaluate,trace


def shape(path,center):
    a=Assembly()
    a.material("coat","728184")
    a.group("post")
    a.block("stop","coat",center,[.12,.12,.12])
    a.group("arm",parent="post")
    a.block("tip","coat",[4,0,0],[.14,.14,.14])
    a.export(path)
    dest=path.parent/(path.name+"_model.glb")
    Solids(path.with_suffix(".glb")).write(dest)
    return dest


with TemporaryDirectory() as temp:
    d=Path(temp)
    path=shape(d/"slide",[5.5,0,0])
    rig=Rig(path)
    ops={"arm":{"move":[8,0,0]}}
    # The stop lies between adjacent samples, even with eight uniform steps.
    assert not any(p["overlaps_mm3"] for p in rig.sweep(ops,8))
    hit=evaluate(path,{"poses":{"Pass":ops}})["paths"]["Pass"]
    assert not hit["ok"] and len(hit["contacts"])==1
    assert hit["contacts"][0]["fraction"]==.1875
    shallow=trace(rig,ops,depth=1)
    assert not shallow["ok"] and shallow["unresolved"] and not shallow["contacts"]
    assert trace(rig,{"arm":{"move":[1,0,0]}})["ok"]
    # A common parent motion cannot affect the gap.
    common=trace(rig,{"post":{"angle":720,"move":[50,0,0]}})
    assert common["ok"] and common["intervals"]==1

    path=shape(d/"circle",[0,4,0])
    rig=Rig(path)
    spin={"arm":{"angle":360}}
    assert not any(p["overlaps_mm3"] for p in rig.sweep(spin,2))
    assert trace(rig,spin)["contacts"][0]["fraction"]==.25
    assert trace(rig,{"arm":{"angle":-90}})["ok"]
    # Extra clearance is a failure even when volumes never overlap.
    close=Rig(shape(d/"close",[4.18,0,0]))
    assert trace(close,{},.1)["ok"]
    assert trace(close,{},.6)["contacts"]
    for mm,depth in [(-1,1),(0,-1),(0,21),(float("nan"),2)]:
        try:
            trace(rig,spin,mm,depth)
            raise AssertionError("invalid settings accepted")
        except ValueError:
            pass

print("PASS")
