from tempfile import TemporaryDirectory
from parts import *
from solid import Solids,load
from compare import world

a=Assembly()
a.material("a","aaaaaa")
a.material("b","222222")
a.group("plate")
a.block("seat","a",[0,0,0],[4,4,2])
a.barrel("CUT_socket","b",-Z*2,Z*2,.55,0,32)
a.group("wheel",[0,0,0],"plate")
a.barrel("spindle","b",-Z*2,Z*2,.50,0,32)
a.barrel("flange","a",Z*.9,Z*1.4,1,0,32)
with TemporaryDirectory() as tmp:
    path=Path(tmp)
    a.export(path/"source")
    m=Solids(path/"source.glb")
    assert len(m.overlaps())==1
    m.recess("wheel","plate")
    assert not m.overlaps()
    metrics=m.write(path/"out.glb")
    assert metrics["plate"]["components"]==1
    assert len(list(world(*load(path/"out.glb"))))==4
    print("PASS")
