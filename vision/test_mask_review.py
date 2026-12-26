"""Synthetic tests for the optional OpenCV review tools."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from mask_review import canny_links, main, measure, overlay


class MaskReviewTests(unittest.TestCase):
    def test_offset_and_overlap(self):
        a = np.zeros((4, 8), bool)
        b = a.copy()
        a[0, 0] = b[3, 4] = True
        self.assertEqual(measure(a, b), dict(iou=0.0, contour_mean_px=5.0,
                         contour_p95_px=5.0, missing_pixels=1, excess_pixels=1))
        b[0, 0] = True
        self.assertEqual(measure(a, b)["iou"], 0.5)
        self.assertAlmostEqual(measure(a, b)["contour_mean_px"], 5 / 3)
        self.assertEqual(measure(b, a)["missing_pixels"], 1)
        self.assertEqual(measure(a, b)["missing_pixels"], 0)
        self.assertEqual(measure(b, a)["contour_mean_px"], measure(a, b)["contour_mean_px"])

    def test_hole_and_frame(self):
        full = np.ones((7, 7), bool)
        hole = full.copy()
        hole[3, 3] = False
        # Both masks have 24 frame pixels. Four hole neighbors are 2 px inside.
        result = measure(full, hole)
        self.assertAlmostEqual(result["contour_mean_px"], 8 / 52)
        self.assertEqual(result["contour_p95_px"], 2)
        self.assertEqual(measure(full, full)["contour_mean_px"], 0)

    def test_empty_and_invalid(self):
        empty = np.zeros((3, 4), bool)
        self.assertEqual(measure(empty, empty)["iou"], 1)
        self.assertEqual(measure(empty, empty)["contour_p95_px"], 0)
        for a, b in ((empty, ~empty), (~empty, empty)):
            result = measure(a, b)
            self.assertEqual(result["iou"], 0)
            self.assertEqual(result["contour_mean_px"], 5)
            self.assertEqual(result["contour_p95_px"], 5)
        for invalid in (empty.T, empty.astype(np.uint8), empty[None]):
            with self.assertRaises(ValueError):
                measure(empty, invalid)

    def test_link_position(self):
        rgb = np.zeros((3, 8, 15, 3), np.uint8)
        rgb[0, :, 7:] = 255
        rgb[1] = 255 - rgb[0]
        rgb[2, 4:] = 255
        mask = np.ones(rgb.shape[:3], bool)
        links = canny_links(rgb, mask)
        self.assertEqual(links.shape, (3, 8, 14))
        self.assertEqual(links.dtype, np.float32)
        expected = np.zeros_like(links)
        expected[:2, :, 6] = 1
        np.testing.assert_array_equal(links, expected)
        mask[:, :, :7] = False
        self.assertFalse(canny_links(rgb, mask).any())
        self.assertEqual(canny_links(rgb[:, :, :1], mask[:, :, :1]).shape, (3, 8, 0))

    def test_overlay_and_cli(self):
        a = np.array([[0, 1], [1, 0]], bool)
        b = np.array([[0, 1], [0, 1]], bool)
        rgb = overlay(a, b)
        self.assertEqual(rgb.shape, (2, 2, 3))
        self.assertEqual(rgb.dtype, np.uint8)
        self.assertGreater(rgb[1, 0, 2], rgb[1, 0, 0])
        self.assertGreater(rgb[1, 1, 0], rgb[1, 1, 2])
        with TemporaryDirectory() as folder:
            ref, pred, out = [Path(folder) / s for s in ("a.png", "b.png", "review")]
            for path, alpha in ((ref, a), (pred, b)):
                rgba = np.zeros((2, 2, 4), np.uint8)
                rgba[:, :, 3] = alpha
                path.write_bytes(cv2.imencode(".png", rgba)[1].tobytes())
            main([str(ref), str(pred), str(out)])
            self.assertEqual(json.loads((out / "metrics.json").read_text()), measure(a, b))
            png = np.frombuffer((out / "overlay.png").read_bytes(), np.uint8)
            np.testing.assert_array_equal(cv2.imdecode(png, cv2.IMREAD_COLOR)[:, :, ::-1], rgb)


if __name__ == "__main__":
    unittest.main()
