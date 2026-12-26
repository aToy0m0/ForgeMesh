"""End-to-end checks for top features, with no images or models stored in the tree."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

import cv2
import numpy as np

from opening import capture, infer, run
from parts import Assembly, chamfered
from shell import build, frames
from turntable import generate


def sample(path, kind):
    def section(z, inner=False):
        dims = (4, 2.6, .4) if inner else (8, 6, .8)
        return [[x, y, z] for x, y in chamfered(*dims)]

    rings = [section(-2), section(2)]
    if kind != "flat":
        rings.extend([section(2, True), section(.8 if kind == "pocket" else -2, True)])
    body = Assembly()
    body.material("alloy", "A8B6C1", .32, .38)
    body.group("case")
    body.skin("solid", "alloy", rings, crease=1, loop=kind == "hole")
    body.export(path)
    return path.with_suffix(".glb")


class OpeningTests(unittest.TestCase):
    def test_hidden_features(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            masks = []
            for kind in ["flat", "pocket", "hole"]:
                base = root/kind
                base.mkdir()
                glb = sample(base/"part", kind)
                generate(glb, base/"circle", views=8, size=256, rays=0)
                _, m, a, s = frames(base/"circle")
                masks.append(m)
                p = base/"base"
                original = build(p, m, a, s, "orbit")
                images = base/"five"
                capture(glb, p, images, solid="case_solid")
                self.assertEqual(len(list(images.glob("*.png"))), 5)
                glb.unlink()  # Fitting must work without source geometry.
                out = base/"recovered"
                result = run(images, p, out)
                self.assertEqual(result, json.loads((out/"result.json").read_text()))
                self.assertEqual(result["audit"]["topology_issues"], 0)
                self.assertGreater(min(result["input_iou"]), .97)
                if kind == "flat":
                    self.assertEqual(result["status"], "no closed top edge")
                    self.assertEqual(result["glb"], original["glb"])
                elif kind == "pocket":
                    self.assertEqual(result["status"], "pocket")
                    self.assertAlmostEqual(result["depth_mm"], 12, delta=.5)
                else:
                    self.assertEqual(result["status"], "through")
                    self.assertTrue(json.loads((out/"shell.json").read_text())["parts"][0]["loop"])
                with self.assertRaises(FileExistsError):
                    run(images, p, out)
                (images/"top.png").write_bytes(b"invalid")
                with self.assertRaisesRegex(ValueError, "Image changed"):
                    run(images, p, base/"bad")
                self.assertFalse((base/"bad").exists())
            np.testing.assert_array_equal(masks[0], masks[1])
            np.testing.assert_array_equal(masks[0], masks[2])

    def test_no_floor_from_paint(self):
        data = np.zeros((5, 256, 256, 4), dtype="u1")
        data[:, 20:236, 20:236] = [195, 192, 190, 255]
        points = np.rint(np.array(chamfered(84, 60, 10))+128).astype("i4")
        cv2.fillConvexPoly(data[0], points, (55, 58, 61, 255))
        sections = np.array([[-1., -4, 4, -4, 4, .4], [1., -4, 4, -4, 4, .4]])
        result, loop, record = infer(data, 2600, 60, sections)
        self.assertEqual(record["status"], "no supported floor")
        self.assertFalse(loop)
        np.testing.assert_array_equal(result, sections)
        for bad in (data[1:], data.astype("f"), data[:, :99]):
            with self.assertRaises(ValueError):
                infer(bad, 2600, 60, sections)
        with self.assertRaises(ValueError):
            infer(data, 2600, 60, sections[::-1])
        cv2.fillConvexPoly(data[0], points, (0, 0, 0, 0))
        with self.assertRaisesRegex(ValueError, "wall"):
            infer(data, 1000, 60, sections)
        data[0, 40:65, 40:65] = 0
        with self.assertRaisesRegex(ValueError, "Multiple"):
            infer(data, 2600, 60, sections)


if __name__ == "__main__":
    unittest.main()
