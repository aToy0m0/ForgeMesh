"""Mesh connectivity labels for images returned by ForgeMesh Scene.render."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from skimage.measure import label


def patches(triangles, degrees=12., tolerance=1e-6):
    """Merge shallow adjoining faces, ignoring split vertex normals and UV seams.

    Positions use the scene unit (meters). Non-manifold edges stay separate.
    The angular test is local, so a gently curved strip can be one region.
    """
    p = np.asarray(triangles[:, :, :3], dtype=np.float64)
    if not (0 <= degrees < 90 and tolerance > 0 and np.isfinite(p).all()):
        raise ValueError("invalid geometry or patch parameters")
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)
    _, v = np.unique(np.rint(p.reshape(-1, 3) / tolerance).astype(np.int64),
                     return_inverse=True, axis=0)
    v = v.reshape(-1, 3)
    # Pack undirected edges as integer keys, keeping their owning triangle IDs.
    w = v[:, [1, 2, 0]]
    keys = (np.minimum(v, w) * (v.max() + 1) + np.maximum(v, w)).ravel()
    order = np.argsort(keys)
    _, start, counts = np.unique(keys[order], return_index=True, return_counts=True)
    start = start[counts == 2]
    i, j = order[start] // 3, order[start + 1] // 3
    keep = np.einsum("ij,ij->i", n[i], n[j]) >= np.cos(np.deg2rad(degrees)) - 1e-9
    graph = coo_matrix((np.ones(keep.sum(), dtype=bool), (i[keep], j[keep])),
                       shape=(len(p), len(p))).tocsr()
    return connected_components(graph, directed=False)[1] + 1


def visible(maps, groups):
    """Return 4-connected visible regions, camera normals and relative depth.

    The camera convention is right, up, toward camera. Zero denotes background.
    """
    ids = maps["triangle"]
    mask = ids >= 0
    if not np.any(mask):
        raise ValueError("empty camera view")
    if ids.max() >= len(groups):
        raise ValueError("triangle outside patch table")
    group = np.where(mask, groups[ids], 0)
    regions = label(group, background=0, connectivity=1)
    if regions.max() >= 65536:
        raise ValueError("too many visible regions")
    normals = maps["normal"] @ maps["axes"].T
    normals[:, :, 1] *= -1
    d = maps["depth"]
    extent = np.ptp(d[mask])
    relative = np.zeros_like(d)
    if extent > 1e-8:
        relative[mask] = (d[mask] - d[mask].min()) / extent
    return regions.astype("uint16"), normals.astype("float32"), relative
