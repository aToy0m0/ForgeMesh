from tempfile import TemporaryDirectory
from pathlib import Path
from parts import *
from compare import load,world
from inspect_mesh import topology,solids

patch=[[(0,0,0),(2,0,0),(0,0,1)],[(0,2,0),(2,2,2),(0,2,1)]]
for u,v,z in [(.75,.25,.5),(.25,.75,.5),(1,1,2),(0,0,0)]:
    hit,normal=surface_anchor(patch,0,u,v,-Z)
    assert np.allclose(hit,[2*u,2*v,z]) and normal@Z<0

m=Assembly()
m.material("alloy","909090")
m.group("Carrier")
path=[[0,0,0],[4,0,0],[4,4,0],[0,4,0]]
for i,(c,t,length) in enumerate(pitch_path(path,8)):
    assert length==2
    m.block("pad"+str(i),"alloy",c,[.5,1,length*.9],.05,.08,basis(t,Z))
with m.frame([2,2,0],np.diag([1,-1,1])):
    m.group("Hub",[0,0,0],"Carrier")
    m.barrel("bush","alloy",-Z,Z,1,.1,24,.5)
    m.tube("handle","alloy",[(0,0,0),(0,0,2),(0,3,2),(2,3,2)],.12,.42)
    try:
        m.tube("bad","alloy",[(0,0,0),(0,1,0),(0,1,.25)],.12,.42)
        raise AssertionError("accepted a folded bend")
    except ValueError as e:
        assert "bend" in str(e)
with TemporaryDirectory() as tmp:
    path=Path(tmp)/"fixture"
    stats=m.export(path)
    assert len(stats["parts"])==10
    doc,data=load(path.with_suffix(".glb"))
    assert len(list(world(doc,data)))==2
    for label,group,t,n in solids(doc,data):
        assert not topology(t,n),label
    print("PASS")
