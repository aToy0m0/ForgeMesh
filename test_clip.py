from pathlib import Path
from tempfile import TemporaryDirectory

import json
import numpy as np
from clip import export_clip
from parts import Assembly
from solid import Solids
from ue_rig import read_rig

a = Assembly()
a.material("blue","236c78")
a.group("Body")
a.block("body","blue",[0,0,8],[7,8,2])
a.group("Pad",[0,0,1],"Body")
a.block("pad","blue",[0,0,1],[14,10,2])
spec = dict(ground=["Pad"])
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    a.export(root/"raw")
    source = root/"assembly.glb"
    Solids(root/"raw.glb").write(source)
    def sample(x,y):
        return dict(offset_xy_cm=[x,y],ops=dict(Pad=dict(move=[-x,-y,0])))
    clip = dict(fps=30,frames=[sample(2*i,i) for i in range(4)])
    out = root/"bundle"
    for opts in [dict(clip,fps=0),dict(clip,frames=[sample(0,0)]*2),
                 dict(clip,frames=[dict(ops={},offset_xy_cm=[0])]*3)]:
        try:
            export_clip(source,out,spec,opts)
        except ValueError:
            continue
        raise AssertionError(opts)
    slide = dict(fps=30,frames=[dict(ops={},offset_xy_cm=[i,0]) for i in range(3)])
    issue = export_clip(source,out,spec,slide)
    assert issue["max_drift_mm"]==20 and "slip" in issue["failures"][2]
    assert not out.exists()
    jump = dict(fps=120,frames=[sample(0,0),sample(6,0),sample(0,0)])
    issue = export_clip(source,out,spec,jump)
    assert not issue["ok"] and issue["failures"][1]==["pressure"] and not out.exists()
    report = export_clip(source,out,spec,clip,name="Stand")
    assert report["ok"] and report["max_drift_mm"]<1.e-6 and report["seconds"]==.1
    data = read_rig(out/"rig")
    assert data["fps"]==30 and len(data["poses"]["Stand"])==4
    assert np.allclose(data["poses"]["Stand"][-1][0][:3],[6,-3,0])
    assert np.allclose(data["poses"]["Stand"][-1][1][:3],[-6,3,1])
    review = (out/"review.html").read_text(encoding="utf-8")
    payload = json.loads(review.split('id="payload">')[1].split("</script>")[0])
    assert payload["poses"][0]["fps"]==30
    last = payload["poses"][0]["frames"][-1]
    assert np.allclose(last["matrices"][1][12:15],[0,.01,0])
    assert last["balance"]["pressure"] is None
    assert last["balance"]["contacts"]==["Pad"] and str(root) not in review
    try:
        export_clip(source,out,spec,clip)
    except ValueError:
        pass
    else:
        raise AssertionError("replaced an output")
print("PASS planted feet, actor motion, pressure, drift, exported keys and review")
