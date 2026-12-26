"""Visible geometry is sampled at RGB pixel centers, independently of paint."""
import numpy as np
from pathlib import Path
from tempfile import TemporaryDirectory
from parts import Assembly
from studio import Scene

with TemporaryDirectory() as tmp:
    stem=Path(tmp)/"sheet"
    shape=Assembly()
    shape.material("white","eff2f5")
    shape.group("panel")
    shape.fold("lid","white",[[-4,-2,0],[0,-2,0],[4,-2,-2],
                              [-4,2,0],[0,2,0],[4,2,-2]],
               [[0,1,4,3],[1,2,5,4]],[0,0,-.5])
    shape.export(stem)
    scene=Scene(stem.with_suffix(".glb"))
    camera=dict(eye=(0,0,1),up=(0,1,0),size=(100,60),scale=1000,center=(0,0,0),rays=1)
    original=scene.render(**camera)
    rgb,g=scene.render(**camera,capture=True)
    assert np.array_equal(original,rgb)
    lit,h=scene.render(**camera,capture=True,lighting="strip",light_angle=40,threads=1)
    assert not np.array_equal(lit,rgb)
    for key in ("normal","depth","triangle"):
        assert np.array_equal(g[key],h[key])
    mask=g["triangle"]>=0
    assert mask.sum()==80*40 and np.unique(g["triangle"][mask]).size==4
    assert (g["normal"][~mask]==0).all()
    assert np.allclose(g["normal"][10:50,10:50],[0,0,1])
    assert np.allclose(g["normal"][10:50,50:90],[1/np.sqrt(5),0,2/np.sqrt(5)])
    assert np.allclose(g["depth"][30,10:50],0)
    assert np.allclose(g["depth"][30,50:90],-(np.arange(40)+.5)/2000)
    with np.testing.assert_raises(ValueError):
        scene.render(**camera,capture=True,aa=2)
print("PASS")
