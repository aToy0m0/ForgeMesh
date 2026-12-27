"""Lift one annotated sheet from a height map with the native plane solver."""
import ctypes as ct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np


@dataclass
class Sheet:
    vertices: np.ndarray
    facets: list
    normals: np.ndarray
    samples: np.ndarray
    rmse: np.ndarray
    owner: np.ndarray
    free_parameters: int
    iterations: int


@lru_cache(maxsize=1)
def _library():
    root = Path(__file__).resolve().parent / "depth" / "build"
    names = ("forge_depth.dll", "libforge_depth.so", "libforge_depth.dylib")
    path = next((p / name for p in (root, root / "Release") for name in names
                 if (p / name).is_file()), None)
    if path is None:
        raise FileNotFoundError("build the depth extension under vision/depth/build")
    lib = ct.CDLL(str(path))
    flags = ("C_CONTIGUOUS", "ALIGNED")
    real = np.ctypeslib.ndpointer(dtype=np.float64, flags=flags)
    index = np.ctypeslib.ndpointer(dtype=np.int32, flags=flags)
    i, d = ct.c_int, ct.c_double
    lib.fm_lift_depth.argtypes = [i, i, real, real, i, real, i, index, i, index,
                                  real, d, d, i, index, i, real, real, real, index, index]
    lib.fm_lift_depth.restype = i
    return lib


def _indices(row, length, n):
    if len(row) != length or any(isinstance(i, bool) or not isinstance(i, (int, np.integer))
                                  or not 0 <= i < n for i in row):
        raise ValueError("invalid vertex index")
    return list(map(int, row))


def _loops(uv, facets):
    """Check the shared disk before fitting. The exporter also checks the backing."""
    n = len(uv)
    if not 1 <= len(facets) <= 256:
        raise ValueError("expected 1 to 256 facets")
    seen, rim, loops = set(), {}, []
    for row in facets:
        if not 3 <= len(row) <= 128 or len(set(row)) != len(row):
            raise ValueError("expected a simple loop of 3 to 128 different corners")
        face = _indices(row, len(row), n)
        loops.append(face)
        for i, j in zip(face, face[1:] + face[:1]):
            if (i, j) in seen:
                raise ValueError("inconsistent winding or duplicate edge")
            seen.add((i, j))
    if len(seen) > 4096 or len({i for i, j in seen}) != n:
        raise ValueError("too many corners or unused vertices")
    for i, j in seen:
        if (j, i) not in seen:
            if i in rim:
                raise ValueError("branched outer rim")
            rim[i] = j
    if not rim or 2 * (n + len(loops) - 1) != len(seen) + len(rim):
        raise ValueError("expected one disk")
    start = step = next(iter(rim))
    while step in rim:
        step = rim.pop(step)
    if rim or step != start:
        raise ValueError("expected one continuous rim")
    # Reject crossings, T junctions and collinear overlaps, even below pixel size.
    edges = np.array([(i, j) for i, j in seen if i < j or (j, i) not in seen])
    a, b = uv[edges.T]
    def side(p, q, r):
        u, v = q - p, r - p
        return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    for j, (p, q) in enumerate(zip(a, b)):
        s = side(p, q, uv)
        on = (abs(s) < 1e-9) & (((uv - p) * (uv - q)).sum(axis=1) <= 0)
        on[edges[j]] = False
        if (on.any() or ((s[edges[:, 0]] * s[edges[:, 1]] < 0) &
                         (side(a, b, p) * side(a, b, q) < 0)).any()):
            raise ValueError("crossing or overlapping projected edges")
    return loops


def _maps(depth, weights, pixels_per_unit, origin, distance):
    z = np.require(depth, dtype=np.float64, requirements=["C", "A"])
    w = np.ones_like(z) if weights is None else np.require(weights, dtype=np.float64, requirements=["C", "A"])
    if (z.ndim != 2 or not 1 <= min(z.shape) <= max(z.shape) <= 4096 or w.shape != z.shape or
            not np.isfinite(w).all() or (w < 0).any() or not np.isfinite(z[w > 0]).all()):
        raise ValueError("expected matching maps with finite valid heights and nonnegative weights")
    height, width = z.shape
    center = (width / 2, height / 2) if origin is None else origin
    sx, sy = np.broadcast_to(np.asarray(pixels_per_unit, dtype=float), (2,))
    if len(center) != 2 or (distance is not None and distance <= 0):
        raise ValueError("invalid camera")
    camera = np.array([*center, sx, sy, 0 if distance is None else distance], dtype=np.float64)
    if camera.shape != (5,):
        raise ValueError("invalid camera")
    return z, w, camera


def lift(depth, uv, facets, *, pixels_per_unit=1., origin=None, distance=None,
         weights=None, ties=(), pins=(), margin=0.5, huber=1.):
    """Fit positive-toward-camera heights in the same units as the image plane.

    uv uses pixel corners (right, down). XYZ is right, up, toward the camera.
    Supply a finite camera distance for perspective. Zero weights omit pixels.
    ties are pairs of equal-height corners. pins are (corner, height, weight)
    triples where a zero weight fixes the height exactly. huber is in affine
    height units. Missing face support is reported as a NaN residual.
    """
    z, w, camera = _maps(depth, weights, pixels_per_unit, origin, distance)
    height, width = z.shape
    uv = np.require(uv, dtype=np.float64, requirements=["C", "A"])
    if (uv.ndim != 2 or uv.shape[1] != 2 or not 3 <= len(uv) <= 512 or
            not np.isfinite(uv).all() or len(np.unique(uv, axis=0)) != len(uv)):
        raise ValueError("expected distinct 2D corners")
    n = len(uv)
    loops = _loops(uv, facets)
    sizes = np.array(list(map(len, loops)), dtype=np.int32)
    ids = np.array([i for face in loops for i in face], dtype=np.int32)
    pairs = np.array([_indices(row, 2, n) for row in ties], dtype=np.int32)
    fixed = np.array([(_indices([i], 1, n)[0], float(v), float(k)) for i, v, k in pins], dtype=np.float64)
    vertices, metrics = np.empty((n, 3)), np.empty((len(loops), 5))
    owner, stats = np.empty(z.shape, dtype=np.int32), np.empty(2, dtype=np.int32)
    code = _library().fm_lift_depth(width, height, z, w, n, uv, len(loops), sizes, len(ids), ids,
                                    camera, margin, huber, len(pairs), pairs, len(fixed), fixed,
                                    vertices, metrics, owner, stats)
    if code:
        errors = {1: "invalid geometry, camera, depth or constraints", 2: "overlapping facets",
                  3: "inconsistent height constraints", 4: "all heights fixed by constraints",
                  5: "insufficient independent depth samples", 6: "sheet crosses the camera plane"}
        if code in errors:
            raise ValueError(errors[code])
        raise RuntimeError("native depth solve failed")
    metrics[metrics[:, 3] == 0, 4] = np.nan
    return Sheet(vertices, loops, metrics[:, :3], metrics[:, 3].astype(int), metrics[:, 4],
                 owner, int(stats[0]), int(stats[1]))
