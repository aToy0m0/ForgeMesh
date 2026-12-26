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
with np.testing.assert_raises(ValueError):
    region_metrics(truth*0,truth)
for prob,gap in product([0.,.5,1.], [True,False]):
    result=partition(np.full(a.shape,prob),a|np.roll(a,3,axis=1),.35,gap,.01)
    assert len(np.unique(result[result>0]))==2
print("PASS: one-to-one matching, PQ, disconnected masks and empty cases")
