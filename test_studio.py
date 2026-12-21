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
    def render(view,threads):
        return np.asarray(scene.render(view,(144,106),rays=3,ground=True,
                                       threads=threads,aa=2))
    front=render((1,.7,.3),1)
    assert np.array_equal(front,render((1,.7,.3),2))
    above=render((0,0,1),1)
    assert above.shape==(106,144,3)
    assert np.mean(np.abs(above.astype(float)-front))>8
    assert np.ptp(above)>100 and np.ptp(front)>100
    cap=Scene(path.with_suffix(".glb"),include={"cap"})
    assert len(cap.triangles)<len(scene.triangles)
print("PASS")
