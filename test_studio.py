from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from parts import Assembly
from studio import Scene

a=Assembly()
a.material("paint","3376c9")
a.group("case")
a.block("base","paint",[0,0,5],[32,14,10],1,2)
a.group("cap",[8,0,10],"case")
a.barrel("knob","paint",[8,0,10],[8,0,18],4,.6)
with TemporaryDirectory() as tmp:
    path=Path(tmp)/"probe"
    a.export(path)
    scene=Scene(path.with_suffix(".glb"))
    def render(view,threads,**opts):
        return np.asarray(scene.render(view,(144,106),rays=3,ground=True,
                                       threads=threads,aa=2,**opts))
    front=render((1,.7,.3),1)
    assert np.array_equal(front,render((1,.7,.3),2))
    assert np.array_equal(front,render((1,.7,.3),1,lighting="classic"))
    soft=render((1,.7,.3),1,lighting="softbox")
    assert np.array_equal(soft,render((1,.7,.3),3,lighting="softbox"))
    across=render((1,.7,.3),1,lighting="softbox",light_angle=90)
    assert not np.array_equal(soft,across)
    assert np.array_equal(across,render((1,.7,.3),2,lighting="softbox",light_angle=-270))
    with np.testing.assert_raises(ValueError):
        scene.render(light_angle=90)
    with np.testing.assert_raises(ValueError):
        scene.render(lighting="softbox",light_angle=np.nan)
    strip=render((1,.7,.3),1,lighting="strip",light_angle=90)
    assert np.array_equal(strip,render((1,.7,.3),3,lighting="strip",light_angle=-270))
    assert not np.array_equal(strip,render((1,.7,.3),1,lighting="strip"))
    # Test additive light before the negative lobes of the downsampling filter.
    def raw(mode):
        return np.asarray(scene.render((1,.7,.3),(144,106),rays=3,lighting=mode,
                                       light_angle=90,threads=1,aa=1)).astype(float)
    difference=raw("strip")-raw("softbox")
    assert difference.min()==0 and difference.max()>12
    assert np.array_equal(soft[0,0],strip[0,0])
    assert np.array_equal(soft[0,0],front[0,0])
    assert np.mean(np.abs(soft.astype(float)-front))>1
    with np.testing.assert_raises(ValueError):
        scene.render(lighting="unexpected")
    above=render((0,0,1),1)
    assert above.shape==(106,144,3)
    assert np.mean(np.abs(above.astype(float)-front))>8
    assert np.ptp(above)>100 and np.ptp(front)>100
    cap=Scene(path.with_suffix(".glb"),include={"cap"})
    assert len(cap.triangles)<len(scene.triangles)
print("PASS")
