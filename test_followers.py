import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from motion import Rig
from parts import Assembly, rotation
from solid import Solids
from swept import trace

a=Assembly()
a.material("metal","535960")
a.group("stand")
a.block("stop","metal",[0,5,0],[1,1,1])
a.group("hinge",[0,0,8],"stand")
a.block("rail","metal",[1,0,8],[2,1,1])
a.group("shield",[0,0,0],"stand")
a.block("edge","metal",[5,0,0],[1,1,1])
control=dict(type="hinge",axis=[0,1,0],range=[-90,90])
settings=dict(source="hinge",axis=[0,0,1],ratio=-2)
spec=dict(limits=dict(hinge=control),followers=dict(shield=settings))
with TemporaryDirectory() as tmp:
    src=Path(tmp)/"sample.glb"
    a.export(src.with_name("raw"))
    Solids(src.with_name("raw.glb")).write(src)
    rig=Rig.from_checks(src,spec)
    command=dict(hinge=dict(axis=[0,-1,0],angle=90))
    moved=rig.coupled_ops(command)
    assert set(command)=={"hinge"} and moved["shield"]["angle"]==180
    assert np.allclose(rig.placements(command)["shield"][:3,:3],rotation([0,1,0],180))
    assert not rig.sample(command)["overlaps_mm3"]
    # The source is safely above the stand but the secondary plate clips it midway.
    assert not trace(rig,command)["ok"]
    assert rig.check_step(command,.5)["overlaps_mm3"]
    assert not rig.sample({})["overlaps_mm3"]
    for bad in [dict(shield={}),dict(hinge=dict(angle=1)),
                dict(hinge=dict(angle=100,axis=[0,1,0]))]:
        try:
            rig.placements(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    for bad in [dict(shield=dict(settings,source="shield")),dict(hinge=settings),
                dict(shield=dict(settings,ratio=math.inf)),dict(foo=settings),
                dict(shield=dict(settings,ratio=0)),dict(shield=dict(settings,axis=[0,0,0]))]:
        try:
            Rig.from_checks(src,dict(spec,followers=bad))
        except ValueError:
            continue
        raise AssertionError(bad)
print("PASS hinge sign, follower transforms, mid-path collision and invalid commands")
