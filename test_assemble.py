from tempfile import TemporaryDirectory
from pathlib import Path
import json
from datetime import datetime, timedelta
from hashlib import sha256
from assemble import build
from parts import Assembly
from mesh import load

a=Assembly()
a.material("paint","577082")
a.group("seat")
a.block("plate","paint",[0,0,0],[6,4,2])
a.group("arm",[2,0,3],"seat")
a.block("lever","paint",[6,0,3],[10,2,2])
limits=dict(arm=dict(type="hinge",axis=[0,1,0],range=[-45,180]))
with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    a.export(folder/"lever")
    src=folder/"lever.json"
    dest=folder/"output"
    def attempt(angle):
        check=dict(limits=limits,links=[["arm","seat",20]],
                   poses=dict(raise_arm=dict(arm=dict(axis=[0,1,0],angle=angle))))
        return build(src,dest,check,steps=2,strict=True,preview=False)
    history=folder/"history"
    invalid=attempt(180)
    first,=history.iterdir()
    assert json.loads((first/"log.json").read_text())["status"]=="rejected"
    assert (first/"model.glb").is_file()
    assert not dest.exists() and invalid["failures"]==["pose_raise_arm"]
    bad=invalid["poses"]["raise_arm"]["violations"]
    assert len(bad)==1 and bad[0]["step"]==1
    crossing=invalid["poses"]["raise_arm"]["transition"]
    assert 0<crossing["failed"]["fraction"]-crossing["last_pass"]<.001
    box=bad[0]["overlap_bounds"][0]
    assert box["min_cm"][2]>=-1.00001 and box["max_cm"][2]<=1.00001
    # Parenting nodes in the GLB cannot establish physical attachment.
    floating=build(src,dest,dict(anchor="seat"),preview=False)
    assert not dest.exists() and floating["failures"]==["unmounted"]
    assert floating["bind"]["mounts"]["unmounted"]==["arm"]
    for setting in [-1,181,{"unknown":17},{"seat":float("nan")},False]:
        try:
            build(src,dest,dict(normal_angle_degrees=setting),preview=False)
            raise AssertionError("invalid normal angle")
        except ValueError as error:
            assert "normal angle" in str(error)
            assert not dest.exists()
    assert build(src,folder/"facets",dict(normal_angle_degrees={"seat":0}),
                 preview=False)["ok"]
    try:
        build(src,dest,dict(face_sources="false"),preview=False)
        raise AssertionError("accepted non-boolean option")
    except ValueError as error:
        assert "face_sources" in str(error) and not dest.exists()
    assert build(src,folder/"labels",dict(face_sources=True),preview=False)["ok"]
    doc,_=load(folder/"labels"/"model.glb")
    assert doc["meshes"][0]["primitives"][0]["extras"]["forgeMeshFaceSources"]==[["seat_plate",0,12]]
    assert attempt(-30)["ok"]
    previous=set(history.iterdir())
    assert any(json.loads((p/"log.json").read_text())["status"]=="error" for p in previous)
    assert build(src,folder/"again",dict(links=[["arm","seat",20]]),preview=False)["ok"]
    current,=set(history.iterdir())-previous
    log=json.loads((current/"log.json").read_text())
    assert log["status"]=="passed" and "-JST-" in current.name
    for key in ("started_at_jst","finished_at_jst"):
        assert datetime.fromisoformat(log[key]).utcoffset()==timedelta(hours=9)
    assert sha256((folder/"again/model.glb").read_bytes()).hexdigest()==log["model_sha256"]
    assert (current/"recipe.json").read_bytes()==src.read_bytes()
    assert (current/"model.glb").read_bytes()==(folder/"again/model.glb").read_bytes()
    assert set(f.name for f in dest.iterdir())=={"report.json","model.glb","pose_raise_arm.glb"}
    assert json.loads((dest/"report.json").read_text())["ok"]
    try:
        attempt(-30)
        raise AssertionError("overwrote a directory")
    except ValueError as e:
        assert "exists" in str(e)
print("PASS")
