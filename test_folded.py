"""Shared creases, watertight rims, reflected frames and malformed sheets."""
import copy
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from mesh import load,array
from parts import Assembly

root=Path(__file__).resolve().parent
a=Assembly()
a.material("paint","e2e6ea")
# Two 4 cm by 3 cm projected quads. The common edge is 2 cm higher.
points=[[0,0,0],[4,0,2],[8,0,0],[0,3,0],[4,3,2],[8,3,0]]
faces=[[0,1,4,3],[1,2,5,4]]
for i,d in enumerate([1,-1]):
    a.group("unit"+str(i))
    with a.frame(axes=np.diag([d,1,1])):
        a.fold("lid","paint",points,faces,[0,0,-.4])
with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    stats=a.export(folder/"test")
    assert all(row["triangles"]==20 for row in stats["parts"])
    assert all("fold" not in row for row in stats["parts"])
    measured=a.export(folder/"signed",measure_folds=True)
    assert (folder/"signed.glb").read_bytes()==(folder/"test.glb").read_bytes()
    for part in measured["parts"]:
        report=part["fold"]
        assert len(report["facets"])==2 and len(report["edges"])==7
        for face in report["facets"]:
            assert np.isclose(face["area_cm2"],3*np.sqrt(20))
            assert np.isclose(face["perpendicular_cm"],.4*4/np.sqrt(20))
            assert np.isclose(face["normal"][2],4/np.sqrt(20))
        crease,=[e for e in report["edges"] if e["kind"]!="rim"]
        assert set(crease["vertices"])=={1,4} and crease["facets"]==[0,1]
        assert crease["kind"]=="ridge" and np.isclose(crease["length_cm"],3)
        assert np.isclose(crease["angle_deg"],np.degrees(2*np.arctan(.5)))
        assert all("angle_deg" not in e for e in report["edges"] if e["kind"]=="rim")

    # The same face order can describe the inside of a bend, or a flat parting.
    for lift,kind in [(-2,"valley"),(0,"flat")]:
        trial=copy.deepcopy(a.definition())
        for part in trial["parts"]:
            part["facets"]=[f[::-1] for f in part["facets"]]
            for i in (1,4):
                part["points"][i][2]=lift
        path=folder/"reading.json"
        path.write_text(json.dumps(trial))
        result=json.loads(subprocess.check_output([root/"forge.exe",path,"--measure-folds"]))
        for part in result["parts"]:
            edge,=[e for e in part["fold"]["edges"] if e["kind"]!="rim"]
            assert edge["kind"]==kind and np.isclose(edge["angle_deg"],np.degrees(2*np.arctan(lift/4)))

    doc,data=load(folder/"test.glb")
    for m in doc["meshes"]:
        p=m["primitives"][0]
        positions=array(doc,data,p["attributes"]["POSITION"])
        normals=array(doc,data,p["attributes"]["NORMAL"])
        xyz=positions[array(doc,data,p["indices"]).reshape(-1,3)]
        x,y,z=xyz.transpose(1,0,2)
        assert np.isclose((np.cross(x,y)*z).sum()/6,9.6e-6,atol=1e-10)
        # The ridge shares positions but has one explicit normal per sloping face.
        mask=(abs(positions[:,1]-.02)<1e-6)&(normals[:,1]>.5)
        assert len(np.unique(np.round(normals[mask],4),axis=0))==2
        edges={}
        for tri in xyz:
            for u,v in zip(tri,np.roll(tri,-1,axis=0)):
                k=(tuple(u),tuple(v))
                assert k not in edges
                edges[k]=True
        assert all((b,a) in edges for a,b in edges)

    def reject(**fields):
        original=copy.deepcopy(a.definition())
        original["parts"][0].update(fields)
        src,dst=folder/"invalid.json",folder/"invalid.glb"
        src.write_text(json.dumps(original))
        proc=subprocess.run([root/"forge.exe",src,dst],capture_output=True)
        assert proc.returncode and not json.loads(proc.stdout)["ok"] and not dst.exists(),fields

    reject(back=[0,0,0])
    reject(back=[0,1,0])
    reject(facets=[faces[0]])
    reject(facets=[faces[0],faces[1][::-1]])
    reject(facets=faces+[faces[1]])
    reject(facets=[[0,0,1],[2,3,4,5]])
    reject(facets=[[0,1,7],[2,3,4,5]])
    reject(facets=[[0,1,2,5,4,3]])
    reject(facets=[[0,3,1],[2,4,5]])
    reject(points=points[:4]+[[4,3,2.2],points[5]])
    reject(points=[[0,0,0],[4,0,0],[2,0,0],[0,3,0],[4,3,0],[2,3,0]])
    # Interior vertex shared by four slopes. The boundary is not capped internally.
    b=Assembly()
    b.material("paint","ffffff")
    b.group("roof")
    b.fold("tent","paint",[[0,0,0],[2,0,0],[2,2,0],[0,2,0],[1,1,1]],
           [[0,1,4],[1,2,4],[2,3,4],[3,0,4]],[0,0,.2])
    assert b.export(folder/"roof")["triangles"]==16
print("PASS folded surfaces, creases, mirror, topology and invalid sheets")
