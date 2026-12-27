"""One measured point per visible pixel, intersected by a row and a column."""
import ctypes as ct
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from depth_planes import _library, _maps


@dataclass
class Sections:
    xyz: np.ndarray
    height: np.ndarray
    weights: np.ndarray
    bend: np.ndarray
    step: np.ndarray
    rim: np.ndarray

    @property
    def valid(self):
        return np.isfinite(self.xyz[..., 2])

    @property
    def interior(self):
        return self.valid & (self.rim == 0)

    def runs(self, axis):
        """Rows (0) or columns (1), each as [line, first, exclusive end]."""
        if axis not in (0, 1):
            raise ValueError("use 0 for rows or 1 for columns")
        flags = (self.rim.T if axis else self.rim) >> (2 * axis)
        line, start = np.nonzero(flags & 1)
        _, end = np.nonzero(flags & 2)
        return np.column_stack([line, start, end + 1]).astype(np.int32)

    def save(self, path):
        np.savez_compressed(path, xyz_cm=self.xyz, filtered_cm=self.height, weights=self.weights,
                            bend_deg=self.bend, step_cm=self.step, rim=self.rim,
                            rows=self.runs(0), columns=self.runs(1))

    def write_points(self, path):
        """Export original observations in row order without duplicating intersections."""
        mask = self.valid
        header = ("ply\nformat binary_little_endian 1.0\ncomment units cm\n"
                  f"element vertex {mask.sum()}\nproperty double x\nproperty double y\n"
                  "property double z\nend_header\n")
        with open(path, "wb") as stream:
            stream.write(header.encode("ascii"))
            self.xyz[mask].astype("<f8", copy=False).tofile(stream)


@lru_cache(maxsize=1)
def _scan_function():
    flags = ("C_CONTIGUOUS", "ALIGNED")
    real = np.ctypeslib.ndpointer(dtype=np.float64, flags=flags)
    bits = np.ctypeslib.ndpointer(dtype=np.uint8, flags=flags)
    try:
        fn = _library().fm_scan_profiles
    except AttributeError as e:
        raise RuntimeError("rebuild the native depth extension to use scanlines") from e
    fn.argtypes = [ct.c_int, ct.c_int, real, real, real, ct.c_int, ct.c_double,
                   ct.POINTER(ct.c_int), real, bits]
    fn.restype = ct.c_int
    return fn


def scan(depth, *, weights=None, pixels_per_unit=1., origin=None, distance=None,
         radius=4, noise=1., owner=None):
    """Cross every valid sample with two one-dimensional profiles.

    xyz keeps the original observations. height and weights are the filtered
    inputs for lift(). With sufficient neighbors, positive bend denotes a
    crest and negative bend a valley. Step is the signed difference between
    the two local predictions, looking right or down. Missing fits are NaN.
    An optional lift().owner map limits filtering to the same polygon.
    """
    z, w, camera = _maps(depth, weights, pixels_per_unit, origin, distance)
    if not isinstance(radius, (int, np.integer)) or not 2 <= radius <= 32:
        raise ValueError("scan radius must be an integer from 2 to 32")
    h, width = z.shape
    values = np.empty((h, width, 9), dtype=np.float64)
    rim = np.empty((h, width), dtype=np.uint8)
    labels = None
    if owner is not None:
        if not isinstance(owner, np.ndarray) or owner.shape != z.shape or owner.dtype != np.int32:
            raise ValueError("expected a matching int32 ownership map")
        labels = np.require(owner, requirements=["C", "A"]).ctypes.data_as(ct.POINTER(ct.c_int))
    code = _scan_function()(width, h, z, w, camera, int(radius), noise, labels, values, rim)
    if code == 2:
        raise ValueError("no visible samples")
    if code:
        raise ValueError("invalid camera, height, scan noise or weight")
    return Sections(values[..., :3], values[..., 3], values[..., 4], values[..., 5::2],
                    values[..., 6::2], rim)
