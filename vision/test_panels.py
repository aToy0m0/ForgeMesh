from itertools import product
import numpy as np
from links import pair_targets
from panels import transform,restore,flood
from measure import region_metrics

# A crop without padding, asymmetric bends, a one-pixel lip and a separate island.
y=np.array([[1,1,1,2,2,3,0,4],
            [1,1,2,2,2,3,0,0],
            [5,5,2,2,3,3,0,0],
            [5,5,5,2,3,3,0,0]])
raw=pair_targets(y[None])[0,:2]
for flags in product([False,True],repeat=3):
    ref=transform(y[None],*flags)
    z=pair_targets(ref)[:,:2]
    p=np.concatenate([ref[:,None],z],axis=1)
    out=restore(p,*flags)[0]
    assert np.array_equal(y,out[0])
    assert np.array_equal(raw[0,:,:-1],out[1,:,:-1])
    assert np.array_equal(raw[1,:-1],out[2,:-1])
for fraction in [0,.012,.08]:
    labels=flood(raw,y>0,.5,fraction)
    assert region_metrics(labels,y)["pq"]==1
clean=np.ones((12,17),bool)
cuts=np.zeros((2,*clean.shape))
cuts[0,:,7]=1
cuts[1,2:4,1]=.62
cuts[0,3,:2]=.64
assert len(np.unique(flood(cuts,clean,.5,0)))==3
assert len(np.unique(flood(cuts,clean,.5,.012)))==2
assert flood(cuts,clean,.5,.012)[3,1]==1
assert np.unique(flood(cuts*0,clean,.5,.012)).tolist()==[1]
assert np.unique(flood(cuts*0+1,clean,.5,.012)).tolist()==[1]
print("PASS: directed symmetries, planar faces, islands and fragment absorption")
