from itertools import product
import numpy as np
from scipy.optimize import linear_sum_assignment
from measure import edge_metrics, matched_pixels, region_metrics, partition

u = np.zeros((6,8),bool)
a = u.copy()
a[1:5,3] = True
b = np.roll(a,1,axis=1)
assert edge_metrics(a,b)["bf1"] == 1 and edge_metrics(a,b)["f1"] == 0
assert edge_metrics(a,u)["bf1"] == 0 and edge_metrics(u,u)["f1"] == 1
assert edge_metrics(a|b,a)["bf1"] == 2/3
assert edge_metrics(a,np.roll(a,2,axis=1))["bf1"] == 0
# Cross-check against independent dense assignment on small random graphs.
rng=np.random.default_rng(73)
for _ in range(80):
    x,y=rng.random((2,7,9))<.25
    e=np.argwhere(x)[:,None,:]-np.argwhere(y)[None,:,:]
    match=(abs(e).max(2)<=1).astype(int)
    ij=linear_sum_assignment(match,maximize=True)
    assert matched_pixels(x,y)==int(match[ij].sum())
truth=np.array([[1,1,2,2],[1,1,2,2]])
assert region_metrics(np.ones_like(truth),truth)["pq"] == 0
assert region_metrics(3-truth,truth)["pq"] == 1
assert region_metrics(3-truth,truth)["covering"]==1
assert region_metrics(np.ones_like(truth),truth)["covering"]==.5
unequal=np.array([[1,1,1,2]])
assert region_metrics(np.ones_like(unequal),unequal)["covering"]==.625
assert region_metrics(unequal,np.ones_like(unequal))["covering"]==.75
with np.testing.assert_raises(ValueError):
    region_metrics(truth*0,truth)
for prob,gap in product([0.,.5,1.], [True,False]):
    result=partition(np.full(a.shape,prob),a|np.roll(a,3,axis=1),.35,gap,.01)
    assert len(np.unique(result[result>0]))==2
# Independent set comparisons, including empty background and arbitrary labels.
for _ in range(48):
    x=rng.integers(1,8,(9,15))*10
    y=np.where(rng.random(x.shape)>.25,x,rng.integers(1,4,x.shape))
    found=region_metrics(x,y)
    hits=[]
    for i,j in product(np.unique(x),np.unique(y)):
        iou=((x==i)&(y==j)).sum()/((x==i)|(y==j)).sum()
        if iou>.5:
            hits.append(iou)
    assert found["matches"]==len(hits)
    assert abs(found["pq"]-2*sum(hits)/(len(np.unique(x))+len(np.unique(y))))<1e-12
slivers=np.arange(1,65537).reshape(256,256)
assert region_metrics(slivers,slivers+100)["pq"]==1.
print("PASS: one-to-one matching, sparse PQ, disconnected masks and empty cases")
