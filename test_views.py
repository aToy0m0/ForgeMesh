import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from compare import world, project, compare, camera_axes
from mesh import load, edit, save, array
from fit import fit

root = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    source = folder / "base.glb"
    subprocess.run([root/"forge.exe", root/"probe.json", source], check=True, stdout=subprocess.PIPE)
    doc,data = load(source)
    overhead=dict(eye="y",origin=[150,150],px_per_unit=[186,242])
    assert np.array_equal(camera_axes(overhead),[[0,0,-1],[1,0,0],[0,1,0]])
    plan=project(list(world(doc,data)),overhead,(300,300))[0]
    rotated=project(list(world(doc,data)),dict(overhead,up="z",px_per_unit=[242,186]),
                    (300,300))[0]
    assert np.array_equal(np.rot90(plan,-1),rotated)
    view = dict(eye="z", origin=[160,210], px_per_unit=280, mask="mask.png")
    target = [(i,v*[.85,1,1],idx) for i,v,idx in world(doc,data)]
    ids,_ = project(target,view,(320,240))
    Image.fromarray(ids>=0).save(folder/"mask.png")
    cfg = folder/"views.json"
    cfg.write_text(json.dumps([view]))
    fitted = folder/"fitted.glb"
    old = compare(source,cfg,folder/"old.png")[0]
    fit(source,cfg,fitted)
    new = compare(fitted,cfg,folder/"new.png")[0]
    assert new["iou"] > old["iou"] and new["iou"] > .99
    op = dict(node="Model",profile=dict(along="y",across="x",knots=[[0,1],[1,.7]]))
    out,counts = edit(doc,data,[op])
    assert counts["Model"] and out.startswith(data)
    edited = folder/"edited.glb"
    save(edited,doc,out)
    doc,data = load(edited)
    for p in doc["meshes"][0]["primitives"]:
        n = array(doc,data,p["attributes"]["NORMAL"])
        assert np.allclose(np.linalg.norm(n,axis=1),1)
    try:
        save(edited,doc,data)
    except FileExistsError:
        pass
    else:
        raise AssertionError("unexpected overwrite")
    print("PASS",old["iou"],new["iou"])
