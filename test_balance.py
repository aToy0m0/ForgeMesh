from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from balance import Balance, hull, margin, pressure_track
from motion import Rig
from parts import Assembly
from solid import Solids

polygon = hull([[1,-1],[-1,-1],[0,-1],[1,1],[-1,1],[0,0],[1,1]])
assert len(polygon)==4 and margin(polygon,[0,0])==1
assert margin(polygon,[0,-1])==0 and np.isclose(margin(polygon,[2,2]),-np.sqrt(2))
assert margin(hull([[0,0]]),[3,4])==-5
assert margin(hull([[1,0],[0,0],[2,0]]),[1,1])==-1

a = Assembly()
a.material("plate","808080")
a.group("Deck")
a.block("top","plate",[0,0,6],[10,8,2])
for k,y in [("A",-4),("B",4)]:
    a.group(k,[0,y,1],"Deck")
    a.block("pad","plate",[0,y,1],[8,4,2])
with TemporaryDirectory() as tmp:
    base = Path(tmp)/"raw"
    path = Path(tmp)/"rig.glb"
    a.export(base)
    Solids(base.with_suffix(".glb")).write(path)
    rig = Rig(path,ground=["A","B"])
    b = Balance(rig)
    rest = b.measure({})
    assert rest["contacts"]==["A","B"]
    assert np.isclose(rest["margin_cm"],4)
    assert np.allclose(rest["center_cm"],[0,0,(160*6+128)/288],atol=1.e-5)
    step = b.measure({"A":{"move":[0,0,1]}},[20,30])
    assert step["contacts"]==["B"] and np.isclose(step["margin_cm"],-2)
    assert np.allclose(step["center_cm"][:2],[20,30])
    assert np.isclose(step["lift_cm"]["A"],1)
    loaded = Balance(rig,dict(Deck=1,A=1,B=6))
    assert loaded.mass_kg==8 and np.isclose(loaded.measure({})["center_cm"][1],2.5)
    for weights in [dict(A=1,B=1),dict(A=1,B=1,Deck=0),dict(A=1,B=1,Deck=np.nan)]:
        try:
            Balance(rig,weights)
        except ValueError:
            continue
        raise AssertionError(weights)
    motion = [b.measure({},[.1*x*x,0]) for x in range(5)]
    results = pressure_track(motion,10)
    assert results[0] is results[-1] is None
    assert np.isclose(results[1]["xy_cm"][0],.1-rest["center_cm"][2]*20/980.665)
    assert results[2]["margin_cm"]>0
    motion[2]["center_cm"][2] += 10
    assert pressure_track(motion,10)[2] is None
print("PASS mass moments, edge contacts, support changes and pressure proxy")
