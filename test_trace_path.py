from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from motion import Rig
from parts import Assembly, X, Y, Z, rotation
from solid import Solids
from trace_path import surfaces, trace

a = Assembly()
a.material("coat", "dadcde")
a.material("trim", "273441")
with a.frame((36,-25,17), rotation(X,25) @ np.diag([1,-1,1])):
    a.group("Spindle", (6,1,3))
    a.barrel("outer", "coat", -Y*10, Y*10, 6, 0, 64)
    b = surfaces(a)
    guides = [[-4,-6,0],[4,0,2],[4,5,8]]
    line = trace(a, b, guides, Z, 1)
    assert len(line) == 16
    assert np.allclose(line[[0,10,15], :2], np.array(guides)[:,:2])
    assert np.allclose(np.linalg.norm(line[:,[0,2]],axis=1), 6, atol=.01)
    assert np.all(line[:,2] > 0)
    assert np.allclose(trace(a,b,[[0,0,0],[0,2,0]],-X,1)[:,0], -6, atol=.01)
    for points, normal, step, slope in [
            ([], Z, 1, 3), (guides, Z, 0, 3), (guides, Z, 1, .01),
            (guides, Z, .000001, 3), (guides, Z, 1, -1),
            ([X,X+Z], Z, 1, 3), ([X,8*X], Z, 1, 3),
            ([X,2*X], [0,0,0], 1, 3)]:
        try:
            trace(a, b, points, normal, step, slope)
        except ValueError:
            continue
        raise AssertionError(points)
    a.groove("trim", "trim", line, Z, .26, .15, lift=.22)
with TemporaryDirectory() as tmp:
    out = Path(tmp)/"result.glb"
    a.export(out.with_name("source"))
    metrics = Solids(out.with_name("source.glb")).write(out)["Spindle"]
    assert not metrics["no_surviving_faces"]
    assert metrics["volume_cm3"] < b["Spindle"].volume()*1.e6 - .2
    rig = Rig(out)
    assert rig.parts == {"Spindle":1} and not rig.issues and not rig.inner
print("PASS visible contour, rotated mirror, cut volume and discontinuity checks")
