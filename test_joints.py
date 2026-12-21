"""Analytic distances and sampled hinge / insertion checks."""
import numpy as np
from joints import gap,sweep

a = np.array([[[0.,0,0],[2,0,0],[0,2,0]]])
for b,expected in [(a+[0,0,2],2),(a+[3,0,0],1),(a+.0,0),
                   (a+[.2,.2,0],0),([[[.5,.5,-1],[.5,.5,1],[1,.5,1]]],0),
                   ([[[1,-1,1],[1,1,1],[1,1,2]]],1)]:
    assert np.isclose(gap(a,b),expected)
    assert np.isclose(gap(b,a),expected)

rng = np.random.default_rng(7)
for _ in range(10):
    x,y = rng.random((2,10,3,3))
    y+=np.array([1.1,0,0])
    brute = min(gap(i[None],j[None]) for i in x for j in y)
    assert np.isclose(gap(x,y),brute)

doc=dict(nodes=[dict(name=n,mesh=0,translation=[x,0,0]) for n,x in
                (("arm",0),("base",-2),("stop",3),("tip",.25))],
         meshes=[dict(primitives=[dict(attributes={"POSITION":0},indices=1)])],
         scenes=[dict(nodes=[0,1,2])],
         accessors=[dict(bufferView=0,count=3,componentType=5126,type="VEC3"),
                    dict(bufferView=1,count=3,componentType=5123,type="SCALAR")],
         bufferViews=[dict(byteLength=36),dict(byteOffset=36,byteLength=6)])
doc["nodes"][0]["children"]=[3]
data=a.astype("f4").tobytes()+np.arange(3,dtype="u2").tobytes()
spec=dict(moving=["arm"],mount="base",obstacles=["stop"],axis=[1,0,0],pivot=[0,0,0],
          motion="slide",samples=[0,1],min_gap=.1,max_mount_gap=.01)
start,end=sweep(doc,data,spec)
assert start["mount_near"] and start["gaps"]["stop"]==.75
assert not end["mount_near"] and end["blocked"]==["stop"]
spec.update(motion="hinge",axis=[0,0,1],samples=[0,180])
assert np.isclose(sweep(doc,data,spec)[1]["gaps"]["stop"],3)
print("PASS")
