from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from alloy import tile, finish, resolve
from bake import bake
from mesh import load, array
from parts import Assembly
from solid import Solids
from studio import Scene

a=Assembly()
a.group("sample")
a.material("paint","b16351")
a.material("trim","676768")
a.block("base","paint",[0,0,16],[42,33,22],1.4,6)
a.block("rim","trim",[0,0,30],[39,32,10],2.1,5)
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    a.export(root/"raw")
    Solids(root/"raw.glb").write(root/"body.glb")
    source=root/"part.glb"
    bake(root/"body.glb",source)
    out=root/"surface.glb"
    recipe=dict(paint=dict(preset="steel",repeat=3),trim=dict(preset="titanium"))
    result=finish(source,out,recipe,128)
    assert result==dict(materials=2,patterns=["brushed"],images=3)
    assert tile("cast",32,17)==tile("cast",32,17)!=tile("cast",32,18)
    old,v=load(source)
    new,w=load(out)
    assert len(new["images"])==3 and len(new["textures"])==3
    assert all(b.get("byteOffset",0)%4==0 for b in new["bufferViews"])
    for i,p in enumerate(old["meshes"][0]["primitives"]):
        m=new["materials"][i]
        assert m["normalTexture"]["index"]==2
        assert m["pbrMetallicRoughness"]["metallicRoughnessTexture"]["index"]==1
        for key,k in p["attributes"].items():
            scale=[3,1.5][i] if key=="TEXCOORD_0" else 1
            assert np.allclose(array(old,v,k)*scale,array(new,w,k))
    first,second=Scene(source),Scene(out)
    assert np.array_equal(first.points,second.points)
    def render(scene,n):
        return np.asarray(scene.render(size=(132,138),rays=0,threads=n))
    assert np.array_equal(render(second,1),render(second,2))
    assert not np.array_equal(render(first,1),render(second,1))
    def soft(scene,n):
        return np.asarray(scene.render(size=(132,138),rays=0,threads=n,lighting="softbox"))
    assert np.array_equal(soft(second,1),soft(second,2))
    assert not np.array_equal(soft(first,1),soft(second,1))
    assert not np.array_equal(soft(second,1),render(second,1))
    alt=root/"brushed.glb"
    finish(source,alt,dict(paint=dict(pattern="brushed",relief=1)),64)
    assert not np.array_equal(render(first,1),render(Scene(alt),1))
    for bad in [dict(rough=2),dict(metal=-1),dict(color="fff"),dict(repeat=0),
                dict(pattern="unknown"),dict(preset="wrong"),{"metallic":1}]:
        try:
            resolve(old["materials"][0],bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    try:
        finish(source,out,recipe,32)
    except FileExistsError:
        pass
    else:
        raise AssertionError("overwrote existing mesh")
print("PASS deterministic tiles, map sharing, UV scaling and mapped studio")
