import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from bake import bake
from mesh import load
from part_views import compare_parts, evaluate, sources, visible
from parts import Assembly
from solid import Solids


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("bad input was accepted")


a=Assembly()
a.material("black","222222")
a.group("case")
a.block("plate","black",[0,0,0],[1,4,4])
a.block("lid","black",[2,0,0],[1,2,2])
a.block("plug","black",[-2,0,0],[1,1,1])
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    a.export(root/"parts")
    model=root/"model.glb"
    Solids(root/"parts.glb").write(model,face_sources=True)
    doc,data=load(model)
    view=dict(eye="x",origin=[32,32],px_per_unit=1000,size=[64,64])
    parts=list(sources(doc,data))
    pixels,ids=visible(parts,view)
    assert set(ids)=={"case_plate","case_lid","case_plug"}
    assert np.count_nonzero(pixels)==1600
    assert (pixels[22:42,22:42]==ids["case_lid"]).all()
    assert not (pixels==ids["case_plug"]).any()
    assert np.count_nonzero(pixels==ids["case_plate"])==1200
    assert (visible(parts,dict(view,eye="-x"))[0]==ids["case_plug"]).sum()==100

    Image.new("RGBA",(20,20),(0,0,0,255)).save(root/"square.png")
    Image.new("L",(40,40),255).save(root/"full.png")
    Image.new("L",(5,5),0).save(root/"blank.png")
    def region(label,x=22,y=22,file="square.png"):
        return dict(sources=label.split(),masks=[dict(file=file,offset=[x,y])])
    view["parts"]=dict(lid=region("case_lid"),plug=region("case_plug"),
                       whole=region("case_lid case_plate",12,12,"full.png"),
                       shifted=region("case_lid",32))
    config=root/"views.json"
    config.write_text(json.dumps([view]),encoding="utf-8")
    report=compare_parts(model,config,root/"out")
    scores=report["views"][0]["parts"]
    assert scores["whole"]["iou"]==scores["lid"]["iou"]==1
    assert scores["shifted"]["iou"]==1/3 and scores["shifted"]["missing"]==200
    assert scores["shifted"]["centered_iou"]==1 and scores["shifted"]["shift_px"]==[10,0]
    assert scores["whole"]["shift_px"]==[0,0] and scores["whole"]["centered_iou"]==1
    assert scores["plug"]["shift_px"] is None and scores["plug"]["centered_iou"] is None
    moved=dict(evaluate(pixels,ids,{"lid":region("case_lid",2,29)},root))["lid"]
    assert moved["shift_px"]==[-20,7] and moved["centered_iou"]==1
    # A recentered frame that extends off the canvas must retain its full area.
    edge=dict(evaluate(pixels,ids,{"ring":region("case_plate",0,0)},root))["ring"]
    assert edge["shift_px"]==[-22,-22] and edge["centered_iou"]==0
    off=dict(evaluate(pixels,ids,{"all":region("case_lid case_plate",0,0)},root))["all"]
    assert off["shift_px"]==[-22,-22] and off["centered_iou"]==.25
    assert scores["plug"]["projected"]==scores["plug"]["iou"]==0
    assert np.array_equal(pixels,np.asarray(Image.open(root/"out"/"view-00.png")))
    assert json.loads((root/"out"/"scores.json").read_text())==report
    reject(compare_parts,model,config,root/"out")
    for bad in (region("unknown"),region("case_lid",49),region("case_lid",-1),
                region("case_lid",file="blank.png"),region("")):
        reject(lambda:list(evaluate(pixels,ids,{"bad":bad},root)))
    for span in ([],[["part",0,1]],[["part",1,36]],[["part",0,37]],
                 [["part",0,0]],[["part",False,36]],[["part",0,36.0]],
                 [["part",0,12],["other",11,24]]):
        broken=deepcopy(doc)
        broken["meshes"][0]["primitives"][0]["extras"]["forgeMeshFaceSources"]=span
        reject(lambda:list(sources(broken,data)))
    for size in ([-1,64],[8,0],["1",2],[999999,1]):
        reject(visible,parts,dict(view,size=size))
    bake(model,root/"static.glb")
    reject(lambda:list(sources(*load(root/"static.glb"))))
    config.write_text(json.dumps([view,dict(view,parts={"bad":region("unknown")})]))
    reject(compare_parts,model,config,root/"incomplete")
    assert not (root/"incomplete").exists()
print("PASS")
