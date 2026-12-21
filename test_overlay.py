"""Test mask identity, local sheet registration and the offline report boundary."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from compare import compare,project,world
from mesh import load
from overlay import overlay

with TemporaryDirectory() as tmp:
    d=Path(tmp)
    source=d/"demo.glb"
    root=Path(__file__).parent
    subprocess.run([root/"forge.exe",root/"probe.json",source],check=True,capture_output=True)
    view=dict(eye="z",mask="front.png",origin=[160,210],px_per_unit=[220,280])
    target=project(list(world(*load(source))),view,(320,240))[0]>=0
    Image.fromarray(target).save(d/"front.png")
    cfg=d/"views.json"
    cfg.write_text(json.dumps([view]))
    stats=compare(source,cfg,d/"result.png")
    out=d/"review.html"
    assert overlay(source,cfg,out,title="</script>test")==stats
    assert stats[0]["iou"]==1
    html=out.read_text(encoding="utf-8")
    assert "</script>test" not in html and "data:image/png;base64," in html
    sheet=d/"source.png"
    Image.new("RGB",(400,300),"white").save(sheet)
    for panel in ([2,3,320,240,0,0],[20,2,150,200,30,5]):
        view["panel"]=panel
        cfg.write_text(json.dumps([view]))
        assert overlay(source,cfg,d/(str(panel[0])+".html"),sheet,"ja")==stats
    for panel in ([],[1,0,0,200,0,0],[0,0,310,240,24,0],[395,0,11,30,0,0]):
        view["panel"]=panel
        cfg.write_text(json.dumps([view]))
        try:
            overlay(source,cfg,d/"invalid.html",sheet)
            raise AssertionError("accepted invalid panel")
        except ValueError:
            assert not (d/"invalid.html").exists()
    try:
        overlay(source,cfg,out)
        raise AssertionError("overwrote an existing report")
    except ValueError:
        assert out.read_text(encoding="utf-8")==html

print("PASS")
