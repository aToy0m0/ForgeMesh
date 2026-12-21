import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from contours import profiles, contours
from compare import project, world
from mesh import load

# Left elevation. A pixel spans 10 mm horizontally and 5 mm vertically.
v = dict(eye="-z", origin=[5, 5], px_per_unit=[100, 200])
mask = np.zeros((10, 12), bool)
mask[1:8, 3:9] = True
ids = np.full(mask.shape, -1, np.int32)
ids[2:9, 1:8] = 0
ids[3, 0] = 1
names = ["Case", "Switch"]
r = profiles(v, mask, ids, names, band=4)
assert r["station_axis"] == "-Z" and r["first"]["outward"] == "+X"
assert r["target_only_lines"] == [1] and r["mesh_only_lines"] == [8]
a, b = r["first"]["bands"]
assert a == dict(station_cm=-1., samples=2, median_mm=25., peak_mm=30.,
                 peak_pixel=[0,3], peak_node="Switch", edge_nodes={"Case":1,"Switch":1})
assert b["median_mm"] == 20 and r["last"]["mean_abs_mm"] == 10
assert r["last"]["bands"][0]["peak_mm"] == -10
c = profiles(v, mask, ids, names, columns=True, band=20)
assert c["first"]["outward"] == "+Z" and c["station_axis"] == "-X"
assert c["first"]["bands"][0]["peak_pixel"] == [3,2]
assert c["first"]["mean_abs_mm"] == 5 and c["last"]["bands"][0]["median_mm"] == 5
# An empty overlap has no measured edge. A window does not move the outer edge.
r = profiles(v, mask, np.full_like(ids,-1), names)
assert r["first"]["mean_abs_mm"] is None and not r["first"]["bands"]
window = mask.copy()
window[4,5] = False
r = profiles(v, mask, np.where(window,0,-1), names)
assert r["first"]["mean_abs_mm"] == r["last"]["mean_abs_mm"] == 0
for bad in [0, -1, 1.5, False]:
    try:
        profiles(v, mask, ids, names, band=bad)
    except ValueError:
        continue
    raise AssertionError(bad)
root = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    model = folder/"case.glb"
    subprocess.run([root/"forge.exe",root/"probe.json",model],check=True,stdout=subprocess.PIPE)
    view = dict(eye="y", origin=[180,180], px_per_unit=150, mask="plan.png")
    ids,_ = project(list(world(*load(model))),view,(360,360))
    Image.fromarray(ids >= 0).save(folder/"plan.png")
    config = folder/"views.json"
    config.write_text(json.dumps([view]))
    item, = contours(model,config,8)
    assert item["report"]["iou"] == 1 and not item["reference_clipped"]
    assert item["columns"]["first"]["mean_abs_mm"] == 0
    assert item["rows"]["first"]["outward"] == "-Y"
    assert item["columns"]["last"]["outward"] == "+X"
print("PASS signed contour stations, ownership, coverage and view axes")
