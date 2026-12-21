from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from alloy import finish_rig
from motion import Rig
from parts import Assembly
from rig_studio import RigScene
from rigid import export_rigid
from solid import Solids
from studio import Scene


def sorted_rows(t):
    data = np.round(t.reshape(-1,6).astype("f8"),5)
    return data[np.lexsort(data.T[::-1])]


a = Assembly()
a.material("teal","367287")
a.material("steel","818892")
a.group("foot",[10,5,0])
a.block("base","teal",[10,5,0],[14,4,4])
a.group("bar",[13,5,8],"foot")
a.block("link","steel",[17,5,8],[11,2,2])
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    a.export(root/"raw")
    src = root/"model.glb"
    Solids(root/"raw.glb").write(src)
    out = root/"rig"
    ops = dict(foot=dict(axis=[0,0,1],angle=20),bar=dict(axis=[0,1,0],angle=-35))
    export_rigid(src,out,dict(poses=dict(tilt=ops)),2)
    rig = Rig(src)
    scene = RigScene(out)
    for args,model in [((),Scene(src)),(("tilt",2),Scene(rig.pose(ops)[0]))]:
        assert np.allclose(sorted_rows(scene.seek(*args).triangles),sorted_rows(model.triangles))
    coat = root/"finish"
    finish_rig(out,coat,dict(teal=dict(preset="enamel"),steel=dict(preset="steel")),64)
    test = RigScene(coat)
    base = test.triangles.copy()
    local = test.surface_args[0].copy()
    assert set(local[:,18])=={0,1}
    test.seek("tilt",2)
    assert not np.allclose(test.surface_args[0][:,2:5],local[:,2:5])
    assert np.allclose(test.triangles,scene.triangles)
    test.render(size=(128,128),rays=0)
    test.seek()
    assert np.array_equal(test.triangles,base) and np.array_equal(test.surface_args[0],local)
    for bad in [("tilt",3),("missing",0)]:
        try:
            test.seek(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)
print("PASS rigid keys, parent transforms, positions, normals, tangent frames and texture reuse")
