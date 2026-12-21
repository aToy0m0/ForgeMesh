from parts import *
from inspect_mesh import inspect
from tempfile import TemporaryDirectory

m=Assembly()
m.material("metal","606060")
m.group("base")
m.block("main","metal",[0,0,0],[4,4,4])
m.block("hidden","metal",[0,0,0],[1,2,1])
m.block("cross","metal",[2,1,0],[2,2,2])
m.block("free","metal",[0,0,7],[2,2,2])
with TemporaryDirectory() as tmp:
    path=Path(tmp)/"test"
    m.export(path)
    r=inspect(path.with_suffix(".glb"))
    assert r["summary"]["components"]==3 and r["summary"]["crossings"]==1
    assert r["enclosed"]==[["base_hidden","base_main"]]
    assert not r["topology"]
    print("PASS")
