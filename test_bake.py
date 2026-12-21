from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from bake import bake
from parts import Assembly
from mesh import load,save,array
from solid import Solids
from studio import Scene
from motion import Rig
from diagnose import diagnose, edges

a=Assembly()
a.material("paint","2266aa")
a.material("metal","868686")
a.group("frame",[1,0,0])
a.block("body","paint",[0,0,0],[8,8,4],.2)
a.group("rotor",[1,0,5],"frame")
a.block("bar","paint",[3,0,5],[7,2,2],.1)
a.barrel("pin","metal",[1,0,5],[1,0,7],.65)
with TemporaryDirectory() as tmp:
    out=Path(tmp)
    a.export(out/"raw")
    Solids(out/"raw.glb").write(out/"source.glb")
    rig=Rig(out/"source.glb")
    op={"rotor":dict(angle=33,move=[1,2,3])}
    pair,_,_=rig.pose(op)
    save(out/"pose.glb",*pair)
    report=bake(out/"pose.glb",out/"static.glb")
    assert report==dict(triangles=rig.count,sections=2)
    doc,data=load(out/"static.glb")
    assert len(doc["meshes"])==len(doc["nodes"])==1
    stats=diagnose(out/"static.glb",1000)
    assert stats["nodes"]["Assembly"]["problem_edges"]==0
    assert all(p["triangles"]==p["thin_triangles"] and
               not p["invalid_tangents"] and not p["collapsed_uv"] for p in stats["primitives"])
    flat=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
    assert edges(flat)["problem_edges"]==3
    assert edges(np.repeat(flat,2,axis=0))["duplicate_faces"]==1
    for primitive in doc["meshes"][0]["primitives"]:
        attr=primitive["attributes"]
        normal=array(doc,data,attr["NORMAL"])
        tangent=array(doc,data,attr["TANGENT"])
        assert np.allclose(np.linalg.norm(tangent[:,:3],axis=1),1)
        assert np.max(np.abs((normal*tangent[:,:3]).sum(1)))<1.e-6
        assert np.all(np.abs(tangent[:,3])==1)
        uv=array(doc,data,attr["TEXCOORD_0"])
        a,b,c=uv[array(doc,data,primitive["indices"]).reshape(-1,3)].transpose(1,0,2)
        assert np.all(np.linalg.det(np.stack([b-a,c-a],axis=1))>0)
    before,after=Scene(pair),Scene(out/"static.glb")
    assert np.allclose(before.points.min(0),after.points.min(0))
    assert np.allclose(before.points.max(0),after.points.max(0))
    assert np.array_equal(before.render(size=(250,250)),after.render(size=(250,250)))
    bad=bytearray(data)
    tri=array(doc,bad,primitive["indices"])[0,0]
    array(doc,bad,attr["NORMAL"])[tri]*=-2
    save(out/"bad.glb",doc,bad)
    audit=diagnose(out/"bad.glb")["primitives"]
    assert sum(p["invalid_normals"] for p in audit)==1
    assert sum(p["opposed_faces"] for p in audit)>=1
print("PASS")
