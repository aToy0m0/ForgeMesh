"""Drape a polyline onto one exterior surface of an assembly, in centimeters."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from mesh import check
from parts import unit
from solid import Solids


def surfaces(assembly):
    """Freeze a single, pre-trim copy for all the lines in a detailing pass."""
    with TemporaryDirectory() as tmp:
        stem = Path(tmp) / "panels"
        assembly.export(stem)
        return Solids(stem.with_suffix(".glb")).bodies


def trace(assembly, bodies, guide, normal, spacing, max_slope=4):
    """Project toward -normal onto the active body. Return local stations.

    The depth of guide points is immaterial. Sample the visible face, rejecting
    missed rays and depth jumps. Reuse the result for grooves or raised trim.
    """
    p = np.asarray(guide, float)
    n = np.asarray(normal, float)
    check(p.ndim == 2 and p.shape[1:] == (3,) and len(p) >= 2 and
          np.isfinite(p).all(), "invalid path")
    check(n.shape == (3,) and np.isfinite(n).all(), "invalid projection")
    check(np.isfinite([spacing, max_slope]).all() and min(spacing, max_slope) > 0,
          "invalid spacing or slope")
    frame = assembly.linear
    check(np.allclose(frame.T @ frame, np.eye(3)), "use a rigid or mirrored frame")
    name = assembly.active
    check(name in bodies, "no surface for " + str(name))
    body = bodies[name]
    n = unit(n)
    flat = p - np.outer(p @ n, n)
    lengths = np.linalg.norm(np.diff(flat, axis=0), axis=1)
    check(np.all(lengths > 1.e-7), "collapsed projection")
    counts = np.ceil(lengths / spacing)
    check(counts.sum() <= 100000, "too many samples")
    # Convert between local Z-up cm and the finished solid's Y-up meters.
    conversion = np.array([[1,0,0],[0,0,1],[0,-1,0]])
    to_glb = conversion @ frame
    axis = to_glb @ n
    origin = conversion @ assembly.offset / 100
    corners = np.asarray(list(product(*np.reshape(body.bounding_box(), (2,3)).T)))
    limits = (corners - origin) @ axis
    near, far = limits.max() + .01, limits.min() - .01
    points = []
    for i, count in enumerate(counts.astype(int)):
        for j in range(0 if i == 0 else 1, count+1):
            xy = flat[i] + (flat[i+1]-flat[i]) * (j/count)
            pos = origin + to_glb @ xy / 100
            hits = body.ray_cast(pos + near*axis, pos + far*axis)
            where = f"{name} segment {i} sample {j}/{count}"
            check(hits, "missed surface on " + where)
            depth = (np.array(hits[0].position)-origin) @ axis * 100
            if points:
                check(abs(depth - points[-1] @ n) <= max_slope*lengths[i]/count + 1.e-5,
                      "surface discontinuity on " + where)
            points.append(xy + depth*n)
    return np.asarray(points)
