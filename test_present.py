"""Offline viewer payload, mid-path failure and script safety."""
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from parts import Assembly
from solid import Solids
from present import present,axis_trials

a=Assembly()
a.material("paint","11aaa0")
a.group("base")
a.block("base","paint",[0,0,0],[12,4,4])
a.group("arm",[3,0,4],"base")
a.block("beam","paint",[8,0,4],[12,2,2])
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    a.export(root/"raw")
    source=root/"input.glb"
    Solids(root/"raw.glb").write(source)
    target=root/"view.html"
    name="</script><img src=x>"
    checks=dict(poses=dict(test=dict(arm=dict(axis=[0,1,0],angle=180))))
    stats=present(source,target,checks,2,"ja",name)
    assert stats["frames"]==3 and stats["flagged_steps"]=={"test":[1]}
    html=target.read_text(encoding="utf-8")
    assert name not in html and str(root) not in html and "https://" not in html
    payload=json.loads(html.split('id="payload">')[1].split("</script>")[0])
    assert payload["title"]==name and payload["lang"]=="ja"
    frames=payload["poses"][0]["frames"]
    assert [bool(f["overlaps_mm3"]) for f in frames]==[False,True,False]
    assert np.allclose(frames[1]["matrices"][1][12:15],[.03,.04,0])
    expected=sum(p["vertices"]*24+p["count"]*4 for p in payload["parts"])
    assert len(base64.b64decode(payload["binary"]))==expected
    tests=list(axis_trials(dict(limits=dict(
        arm=dict(type="hinge",axis=[0,1,0],range=[-5,10]),
        base=dict(type="slide",axis=[0,0,2],range=[0,5]))),["arm","base"]))
    assert len(tests)==3 and tests[0][2]["arm"]["angle"]==-5
    assert tests[2][2]["base"]["move"]==[0,0,5]
    try:
        present(source,target)
        raise AssertionError("overwrote an existing page")
    except ValueError:
        pass
print("PASS")
