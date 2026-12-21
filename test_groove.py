from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from motion import Rig
from parts import Assembly, Z
from solid import Solids

a = Assembly()
a.material("panel", "909090")
a.material("recess", "302822")
a.group("Cover")
a.block("plate", "panel", [0,0,-1], [16,16,2])
with a.frame([0,0,0], np.diag([-1,1,1])):
    a.groove("outline", "recess", [[-5,0,0],[2,0,0],[2,3,0]], Z, .8, .4,
             lift=.2, floor_ratio=.5)
    a.groove("slope", "recess", [[-5,-3,0],[5,-3,-.2]], Z, 1, .5, lift=.4,
             floor_ratio=1)
for path, width in [([],1), ([[0,0,0],[1,0,0]],0),
                    ([[0,0,0],[0,0,1]],.1),
                    ([[0,0,0],[1,0,0],[0,0,0]],.1),
                    ([[0,0,0],[1,0,0],[1,.1,0]],1)]:
    try:
        a.groove("invalid", "recess", path, Z, width, .1)
    except ValueError:
        continue
    raise AssertionError(path)
with TemporaryDirectory() as tmp:
    stem = Path(tmp)/"part"
    out = Path(tmp)/"grooved.glb"
    a.export(stem)
    metrics = Solids(stem.with_suffix(".glb")).write(out)["Cover"]
    assert not metrics["no_surviving_faces"]
    # Integrated removed volume of a trapezoid sweep plus a ramped rectangle.
    expected = 16*16*2 - 10*.4*(.8+.4)/2 - 10*.6
    assert abs(metrics["volume_cm3"]-expected)<.001
    report = Rig(out).report()
    assert report["components"] == {"Cover":1}
    assert not report["enclosed_voids"] and not report["topology"]
print("PASS booleans, mirrored frame, bevel, ramp and rejected folds")
