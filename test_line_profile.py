import json

import numpy as np
from PIL import Image

from line_profile import brightness_profile


def reject(*args):
    with np.testing.assert_raises(ValueError):
        brightness_profile(*args)


# A vertical stripe against neutral paint. The left edge is at x = 4.
field = np.full((20, 9), 93, np.uint8)
field[:, 4] = 203
field[10, :] = 0
drawing = Image.fromarray(field)
start, end = (4.5, 0), (4.5, 20)
row = brightness_profile(drawing, start, end)
assert row["normal"] == [1, 0]
assert len(row["stations"]) == 31
assert row["offsets"] == [i / 2 for i in range(-8, 9)]
np.testing.assert_allclose(row["signal"], [93] * 7 + [148, 203, 148] + [93] * 7)
assert json.loads(json.dumps(row, allow_nan=False)) == row

# A bilinear color ramp with no symmetry. Reverse the trace and the profile.
y, x = np.mgrid[:25, :25]
pixels = np.stack((x * 10, y * 10, x + y), axis=-1).astype(np.uint8)
ramp = Image.fromarray(pixels)
a, b = [5.5, 7.5], [17.5, 16.5]
one = brightness_profile(ramp, a, b)
two = brightness_profile(ramp, b, a)
np.testing.assert_allclose(one["normal"], [.6, -.8])
for key in ["signal", "low", "high"]:
    np.testing.assert_allclose(one[key], two[key][::-1])
assert np.all(np.array(one["low"]) < one["signal"])
assert np.all(np.array(one["high"]) > one["signal"])
mid = np.array([110., 115., 22.5])
slope = np.array([6., -8., -.2])
wanted = mid + np.array(one["offsets"])[:, None] * slope
np.testing.assert_allclose(one["signal"], wanted @ [.2126, .7152, .0722])

cutout = drawing.convert("RGBA")
assert brightness_profile(cutout, start, end) == row
cutout.putpixel((4, 10), (255, 0, 0, 254))
reject(cutout, start, end)
reject(drawing, [0, 0], [0, 1])
reject(drawing, start, start)
reject(drawing, [-1, 1], end)
reject(drawing, [np.inf, 0], end)
reject(drawing, [np.nan, 1], end)
reject(drawing, [1], [2])
reject(drawing.convert("I"), start, end)
for radius in (0, 33, True, 2.0):
    reject(drawing, start, end, radius)
print("PASS")
