from parts import *
from inspect_mesh import inspect, topology
from diagnose import edges
from tempfile import TemporaryDirectory

# Two closed tetrahedra touching only at their tips have no open edges.
xyz=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]])
shell=xyz[[[0,2,1],[0,1,3],[0,3,2],[1,2,3]]]
touching=np.vstack([shell,-shell[:,::-1]])+[.02,.07,.03]
report=edges(touching)
assert report["problem_edges"]==0 and report["pinched_vertices"]==1
assert report["vertex_samples"]==[[2.,-3.,7.]]
normals=np.cross(touching[:,1]-touching[:,0],touching[:,2]-touching[:,0])
assert topology(touching,np.repeat(normals[:,None,:],3,axis=1))==["nonmanifold_vertex"]
assert edges(np.vstack([shell,-shell[:,::-1]-1.e-7]))["pinched_vertices"]==0
both=edges(np.vstack([touching,shell[:1]+3]))
assert both["pinched_vertices"]==1 and both["problem_edges"]==3
assert edges(np.repeat(shell,2,axis=0))["problem_edges"]==6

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
