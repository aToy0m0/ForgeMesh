import numpy as np
from surfaces import patches, visible

a, b, c, d = (0,0,0), (1,0,0), (1,1,0), (0,1,0)
e, f = (2,0,-1), (2,1,-1)
p = np.array([[a,b,c], [c,d,a], [b,e,f], [b,f,c]])
g = patches(p)
assert g[0] == g[1] and g[2] == g[3] and g[1] != g[2]
assert patches(p, 46).max() == 1
ids = np.array([[0, 1, -1, 0], [1, 1, -1, 0], [-1, -1, 2, 3]])
maps = dict(triangle=ids, axes=np.eye(3), normal=np.zeros((*ids.shape, 3)),
            depth=np.ones(ids.shape, dtype="f4"))
r, n, z = visible(maps, g)
assert r.max() == 3 and r[0,0] == r[0,1] and r[0,0] != r[0,3]
assert not z.any() and (r[ids == -1] == 0).all()
print("PASS")
