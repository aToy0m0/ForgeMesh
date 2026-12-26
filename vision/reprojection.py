"""Optional native Ceres solver for affine 3D shape controls."""
import ctypes as ct
from functools import lru_cache
from pathlib import Path

import numpy as np


@lru_cache(maxsize=1)
def _library():
    folder = Path(__file__).resolve().parent / "ceres" / "build"
    names = ("forge_ceres.dll", "libforge_ceres.so", "libforge_ceres.dylib")
    candidates = (p / name for p in (folder, folder / "Release") for name in names)
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        raise FileNotFoundError("build the Ceres extension under vision/ceres/build")
    lib = ct.CDLL(str(path))
    array = np.ctypeslib.ndpointer(dtype=np.float64, flags=("C_CONTIGUOUS", "ALIGNED"))
    lib.fm_ceres_version.argtypes = []
    lib.fm_ceres_version.restype = ct.c_char_p
    if not hasattr(lib, "fm_reproject_weighted"):
        raise RuntimeError("rebuild the native Ceres extension for this version")
    lib.fm_reproject_weighted.argtypes = [ct.c_int, ct.c_int, array, array, array,
                                          ct.c_double, ct.c_double, array, array]
    lib.fm_reproject_weighted.restype = ct.c_int
    return lib


def version():
    return _library().fm_ceres_version().decode("ascii")


def solve(rows, targets, start, *, weights=None, huber_px=6., prior_px=10.):
    """Minimize robust pixel errors plus a squared penalty on changes from zero.

    rows[i] @ [1, *x] gives homogeneous image coordinates of observation i.
    targets are continuous pixel pairs. Controls are bounded to [-1, 1].
    """
    x = np.array(start, dtype=np.float64, order="C", copy=True)
    a = np.require(rows, dtype=np.float64, requirements=["C", "A"])
    b = np.require(targets, dtype=np.float64, requirements=["C", "A"])
    if (x.ndim != 1 or not 1 <= x.size <= 96 or b.ndim != 2 or
            not 1 <= len(b) <= 32768 or b.shape[1] != 2 or a.shape != (len(b), 3, 1+x.size)):
        raise ValueError("expected N x 3 x (1+K) rows, N x 2 pixels and K controls")
    if not (np.isfinite(a).all() and np.isfinite(b).all() and
            np.all(np.abs(x) <= 1) and 0 < huber_px <= 1e5 and 0 < prior_px <= 1e5):
        raise ValueError("invalid observations, controls or loss scales")
    if not np.all(a[:, 2, 0] + a[:, 2, 1:] @ x > 1e-8):
        raise ValueError("an initial point is behind the camera")
    w = np.ones(len(b)) if weights is None else np.require(weights, dtype=np.float64, requirements=["C", "A"])
    if w.shape != (len(b),) or not np.all((w > 0) & (w <= 1e4)):
        raise ValueError("expected one positive loss weight up to 10000 per observation")
    stats = np.empty(4, dtype=np.float64)
    code = _library().fm_reproject_weighted(x.size, len(b), a, b, w,
                                             huber_px, prior_px, x, stats)
    if code:
        raise RuntimeError({1: "invalid native inputs", 2: "Ceres found no usable solution",
                            3: "Ceres raised an exception"}.get(code, "native solver failed"))
    return x, dict(initial_cost=float(stats[0]), final_cost=float(stats[1]),
                   successful_steps=int(stats[2]), converged=bool(stats[3]))
