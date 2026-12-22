"""Measure how the original pixels change across a traced edge."""
import argparse
import json

import numpy as np
from PIL import Image


def brightness_profile(image, start, end, radius=4):
    """Return a median and quartiles in display RGB units for a directed trace."""
    if image.mode not in ("L", "LA", "RGB", "RGBA"):
        raise ValueError("expected an 8-bit grayscale or RGB drawing")
    if type(radius) is not int or not 1 <= radius <= 32:
        raise ValueError("expected a whole pixel radius from 1 to 32")
    ends = np.asarray([start, end], dtype=float)
    if (ends.shape != (2, 2) or not np.isfinite(ends).all()
            or (ends < 0).any() or (ends > image.size).any()):
        raise ValueError("expected two points within the drawing")
    delta = ends[1] - ends[0]
    length = np.hypot(*delta)
    if length == 0:
        raise ValueError("the trace has zero length")
    normal = np.array([delta[1], -delta[0]]) / length
    # Leave room at the tips for adjoining folds. Coordinates start at the
    # top left corner of the image. The first pixel center is (0.5, 0.5).
    stations = np.linspace(.24, .76, 31)
    centers = ends[0] + stations[:, None] * delta
    offsets = np.arange(-2 * radius, 2 * radius + 1) / 2
    samples = centers + offsets[:, None, None] * normal - .5
    if (samples < 0).any() or (samples > np.array(image.size) - 1).any():
        raise ValueError("profile leaves the drawing, reduce the radius")

    x, y = np.floor(samples).astype(int).transpose(2, 0, 1)
    u, v = samples.transpose(2, 0, 1) - [x, y]
    values = np.zeros(x.shape)
    pixels = np.asarray(image.convert("RGBA"))
    for i, wx in enumerate([1 - u, u]):
        for j, wy in enumerate([1 - v, v]):
            weight = wx * wy
            rgba = pixels[np.minimum(y + j, image.height - 1),
                          np.minimum(x + i, image.width - 1)]
            if ((weight > 0) & (rgba[..., 3] < 255)).any():
                raise ValueError("profile crosses transparency, use the original drawing")
            values += weight * (rgba[..., :3] @ [.2126, .7152, .0722])
    low, signal, high = np.quantile(values, [.25, .5, .75], axis=1)
    return dict(endpoints=ends.tolist(), offsets=offsets.tolist(),
                normal=normal.tolist(), stations=stations.tolist(),
                signal=signal.tolist(), low=low.tolist(), high=high.tolist())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    for coordinate in ("x1", "y1", "x2", "y2"):
        parser.add_argument(coordinate, type=float)
    parser.add_argument("--radius", type=int, default=4,
                        help="distance on either side in pixels (1 to 32, default 4)")
    args = parser.parse_args()
    with Image.open(args.image) as image:
        result = brightness_profile(image, [args.x1, args.y1], [args.x2, args.y2], args.radius)
    print(json.dumps(result, allow_nan=False))
