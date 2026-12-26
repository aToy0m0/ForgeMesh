"""Analytic pinhole tests in meters, independent of the mesh exporter."""
import numpy as np
from PIL import Image
from studio import Scene


center=np.array([.25,-.5,1.])
camera=dict(eye=(0,0,2),up=(0,1,0),center=center,scale=36,size=(200,100),rays=0)
indices=[[0,1,2],[0,2,3]]


def panel(slope,offset=0):
    xy=np.array([[-1,-.5],[1,-.5],[1,.5],[-1,.5]])
    points=np.column_stack([xy,slope*xy[:,0]+offset])+center
    normal=np.array([-slope,0,1])/np.hypot(slope,1)
    return np.column_stack([points,np.tile(normal,(4,1))])[indices]


def scene(*panels):
    model=Scene.__new__(Scene)
    model.triangles=np.ascontiguousarray(np.vstack(panels),dtype="f4")
    model.points=model.triangles[:,:,:3].reshape(-1,3)
    model.materials=np.tile(np.array([1,1,1,0,0,0,0,1],"f4"),(len(model.triangles),1))
    model.surface_args=()
    return model


# On the plane z=x, invert X=x/(1-x/2), Y=y/(1-x/2) at each pixel center.
tilted=scene(panel(1))
rgb,g=tilted.render(**camera,distance=2,capture=True)
assert np.array_equal(rgb,tilted.render(**camera,distance=2,threads=1))
assert g["distance"]==2 and g["scale"]==36 and np.array_equal(g["center"],center)
j,i=np.indices((100,200))
X,Y=(i+.5-100)/36,(50-j-.5)/36
x,y=X/(1+X/2),Y/(1+X/2)
mask=(abs(x)<1)&(abs(y)<.5)
assert np.array_equal(g["triangle"]>=0,mask)
assert np.allclose(g["depth"],np.where(mask,x,0),atol=5e-7)
assert np.allclose(g["normal"][mask],np.array([-1,0,1])/np.sqrt(2))
assert not g["normal"][~mask].any()

# A second plate crosses the sloping surface at x=0.25.
both=scene(panel(1),panel(0,.25))
_,overlap=both.render(**camera,distance=2,capture=True)
row=np.s_[50,80:130]
assert np.array_equal(overlap["triangle"][row]>=2,x[row]<.25)
assert np.allclose(overlap["depth"][row],np.maximum(.25,x[row]),atol=5e-7)

# A side wall at x=0.5 is edge-on in orthographic mode but faces the pinhole.
wall=np.array([[.5,-.5,.5],[.5,.5,.5],[.5,.5,-.5],[.5,-.5,-.5]])+center
side=scene(np.column_stack([wall,np.tile([-1,0,0],(4,1))])[indices])
_,straight=side.render(**camera,capture=True)
_,pinhole=side.render(**camera,distance=2,capture=True)
assert not (straight["triangle"]>=0).any()
assert np.array_equal(np.flatnonzero(pinhole["triangle"][50]>=0),np.arange(114,124))

# A red/green texture split at u=0.5 should change color at x=0.
uv=np.array([[.1,.5],[.9,.5],[.9,.5],[.1,.5]])
mapping=np.zeros((2,20),"f4")
mapping[:,:18]=np.column_stack([uv,np.tile([1,0,1,1],(4,1))])[indices].reshape(2,18)
atlas=np.ones((1,32,32,8),"f4")
atlas[:,:,:16,:3]=[1,0,0]
atlas[:,:,16:,:3]=[0,1,0]
tilted.surface_args=(mapping,atlas,32,1)
paint=np.asarray(tilted.render(**camera,distance=2))
assert paint[50,92,0]>paint[50,92,1] and paint[50,108,0]<paint[50,108,1]

flat=scene(panel(0))
flat.materials[:,6:]=[1,.1]
ortho=np.asarray(flat.render(**camera))
persp=np.asarray(flat.render(**camera,distance=2))
assert np.ptp(ortho[50,65:135,0])==0 and np.ptp(persp[50,65:135,0])>10
aa=flat.render(**camera,distance=2,aa=2)
large=flat.render(**dict(camera,scale=72,size=(400,200)),distance=2)
assert np.array_equal(aa,large.resize(camera["size"],Image.Resampling.LANCZOS))
_,fit=tilted.render(**dict(camera,scale=None,center=None),distance=2,capture=True,margin=.1)
assert np.isclose(fit["scale"],45)

for d in (np.nan,np.inf,-np.inf,0,-1,1,.5,1e40):
    with np.testing.assert_raises(ValueError):
        tilted.render(**camera,distance=d)
with np.testing.assert_raises(ValueError):
    tilted.render(**dict(camera,scale=None),distance=1)
for options in (dict(ground=True),dict(capture=True,aa=2)):
    with np.testing.assert_raises(ValueError):
        tilted.render(**camera,distance=2,**options)
print("PASS")
