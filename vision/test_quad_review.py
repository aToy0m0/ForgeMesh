"""Synthetic tests for optional quad checks."""
from contextlib import redirect_stderr
from io import StringIO
import json
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from quad_review import main, review


def plate(height=1):
    return dict(id="plate", points=[[0, 0, 0], [1, 0, 0], [1, 1, height], [0, 1, 0]],
                facets=[[0, 1, 2, 3]])


class QuadReviewTests(unittest.TestCase):
    def test_bands_and_loop(self):
        rings = [[[0, 0, z], [1, 0, z], [1, 1, z], [0, 1, z]] for z in range(3)]
        for loop, bands in [(False, 2), (True, 3)]:
            part = dict(id="body", sections=rings, loop=loop)
            report = review(dict(parts=[part]))
            self.assertEqual(report["quads"], bands * 4)
            self.assertEqual([(f["part"], f["band"], f["position"]) for f in report["faces"]],
                             [("body", b, i) for b in range(bands) for i in range(4)])
            for key in ("max_ratio", "max_gap_mm", "max_angle_deg"):
                self.assertEqual(report[key], 0.0)

    def test_twisted_winding_and_scale(self):
        for scale in (1e-6, 1, 25):
            part = plate()
            part["points"] = [[x * scale + 2 for x in p] for p in part["points"]]
            part["facets"] = [[0, 1, 2], [0, 1, 2, 3], [0, 3, 2, 1], [1, 2, 3, 0]]
            report = review(dict(parts=[part]))
            self.assertEqual(report["quads"], 3)
            for number, face in enumerate(report["faces"], 1):
                self.assertEqual((face["part"], face["facet"]), ("plate", number))
                # The diagonal cross product is (-1, -1, 2) at unit scale.
                self.assertAlmostEqual(face["ratio"], 2 / (sqrt(6) * (sqrt(3) + sqrt(2))))
                self.assertAlmostEqual(face["gap_mm"], 10 * scale / sqrt(6))
                self.assertAlmostEqual(face["angle_deg"], 60)
                for key in ("ratio", "gap_mm", "angle_deg"):
                    self.assertAlmostEqual(report["max_" + key], face[key])

    def test_no_quads(self):
        part = plate(0)
        part["points"].append([-1, 0.5, 0])
        part["facets"] = [[0, 1, 2], [0, 1, 2, 3, 4]]
        self.assertEqual(review(dict(parts=[part])),
                         dict(quads=0, faces=[], max_ratio=0.0, max_gap_mm=0.0, max_angle_deg=0.0))

    @patch("quad_review.igl.quad_planarity")
    def test_invalid_input_never_reaches_libigl(self, native):
        bad = [dict(plate(), facets=[[0, 1, 2, i]]) for i in (-1, 4, True, 3.0, 2)]
        for point in ([1, 0, 0], [2, 0, 1e-16], [-1, 1, 0], [0, float("inf"), 1],
                      [float("nan"), 1, 1], [1, 2]):
            part = plate()
            part["points"][2] = point
            bad.append(part)
        ring = plate(0)["points"]
        bad.extend([dict(id="body", sections=[ring, ring], loop=True),
                    dict(id="body", sections=[ring, ring[:3]]),
                    dict(id="body", sections=[ring, ring])])
        for part in bad:
            with self.subTest(part=part), self.assertRaises(ValueError):
                review(dict(parts=[part]))
        native.assert_not_called()

    def test_cli_unicode_and_exclusive_output(self):
        with TemporaryDirectory() as folder:
            source, dest = (Path(folder) / s for s in ("形状.json", "検査.json"))
            recipe = dict(parts=[plate()])
            source.write_text(json.dumps(recipe), encoding="utf-8-sig")
            argv = [str(source), str(dest)]
            main(argv)
            result = dest.read_bytes()
            self.assertEqual(json.loads(result), review(recipe))
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(argv)
            self.assertEqual(dest.read_bytes(), result)
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main([str(source), str(Path(folder) / "missing" / "report.json")])
            self.assertFalse((Path(folder) / "missing").exists())


if __name__ == "__main__":
    unittest.main()
