import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from depth_planes import lift, _library
from lift import run, estimate, digest

UV = np.array([[0, 0], [60, 0], [60, 40], [0, 40]])
QUAD = [[0, 1, 2, 3]]
PAIRS = [[0, 0], [30, 0], [60, 0], [60, 40], [30, 40], [0, 40]]
FACETS = [[0, 1, 4, 5], [1, 2, 3, 4]]
V, U = np.mgrid[:40, :60] + .5


class PlaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            _library()
        except FileNotFoundError as e:
            raise unittest.SkipTest(str(e)) from e

    def test_flat_quad(self):
        s = lift(10 + .3 * (U-30) - .4 * (V-20), UV, QUAD, margin=0)
        self.assertEqual(s.facets, QUAD)
        self.assertEqual(s.samples[0], 2400)
        self.assertEqual(s.free_parameters, 3)
        np.testing.assert_allclose(s.vertices[:, 2], [9, 27, 11, -7], atol=1e-9)
        np.testing.assert_allclose(s.normals[0], np.array([-.3, -.4, 1]) / np.sqrt(1.25))
        self.assertLess(s.rmse[0], 1e-9)

    def test_perspective(self):
        d = 53.
        def z(x, y):
            q = .6*x - .25*y + 9
            return q / (1 + q/d)
        raw = z((U-14)/3, (20-V)/2)
        s = lift(raw, UV, QUAD, pixels_per_unit=(3, 2), origin=(14, 20), distance=d)
        x, y = (UV[:, 0]-14)/3, (20-UV[:, 1])/2
        h = z(x, y)
        np.testing.assert_allclose(s.vertices, np.array([x*(1-h/d), y*(1-h/d), h]).T)
        np.testing.assert_allclose(s.vertices @ s.normals[0], np.full(4, s.vertices[0] @ s.normals[0]))

    def test_shared_ridge_responds_to_depth(self):
        for slope in (.25, .5):
            s = lift(20-slope*abs(U-30), PAIRS, FACETS, ties=[(0, 2), (3, 5)], pins=[(1, 20, 0)])
            self.assertEqual(s.free_parameters, 2)
            self.assertEqual(s.facets, FACETS)
            tip = 20 - 30*slope
            np.testing.assert_allclose(s.vertices[:, 2], [tip, 20, tip, tip, 20, tip], atol=1e-9)
            np.testing.assert_allclose(s.normals[:, 0], np.array([-slope, slope])/np.hypot(1, slope))

    def test_concave_sheet_with_outliers(self):
        uv = [[0, 0], [60, 0], [60, 20], [30, 20], [30, 40], [0, 40]]
        depth = 2.5+.14*U
        depth[2:4, 2:10] += 180
        depth[9:12] = np.nan
        s = lift(depth, uv, [range(6)], weights=np.isfinite(depth), huber=.05)
        self.assertTrue((s.owner[20:, 30:] == -1).all())
        self.assertTrue((s.owner[9:12] == -1).all())
        np.testing.assert_allclose(s.vertices[:, 2], 2.5+.14*np.array(uv)[:, 0], atol=.01)

    def test_occluded_slope_requires_a_constraint(self):
        depth = 20 - .5 * abs(U-30)
        with self.assertRaisesRegex(ValueError, "insufficient"):
            lift(depth, PAIRS, FACETS, weights=U < 30)
        s = lift(depth, PAIRS, FACETS, weights=U < 30, pins=[(2, 5, 20)])
        self.assertEqual(s.samples[1], 0)
        self.assertTrue(np.isnan(s.rmse[1]))
        np.testing.assert_allclose(s.vertices[:, 2], [5, 20, 5, 5, 20, 5], atol=1e-9)

    def test_mistakes(self):
        for kwargs in [dict(ties=[(1, 1)]), dict(weights=-U), dict(distance=10.),
                       dict(margin=-1), dict(weights=U*0), dict(pins=[(2, 1, 0), (2, 2, 0)]),
                       dict(pins=[(i, 1, 0) for i in range(3)]), dict(pins=[(-1, 5, 1)])]:
            with self.subTest(kwargs=list(kwargs)), self.assertRaises(ValueError):
                lift(U, UV, QUAD, **kwargs)
        for face in [[0, 2, 3, 1], [0, 1, 1, 3], [0, 3, 6, 2], [0, 1, 3]]:
            with self.assertRaises(ValueError):
                lift(U, UV, [face])
        with self.assertRaises(ValueError):
            lift(U, PAIRS, [FACETS[0], FACETS[1][::-1]])

    def test_draft_and_solid(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            spec, source = root / "drawing.json", root / "z.npy"
            config = dict(uv=PAIRS, facets=FACETS, range_cm=[1, 16], pixels_per_unit=5)
            spec.write_text(json.dumps(config), encoding="utf8")
            np.save(source, 1 - abs(U - 30) / 30)
            draft = run(spec, source, root / "draft", draft=True)
            self.assertEqual(draft["uv_px"], PAIRS)
            self.assertFalse((root / "draft/plate.glb").exists())
            np.testing.assert_allclose(np.array(draft["vertices_cm"])[:, 2],
                                       [1, 16, 1, 1, 16, 1], atol=1e-8)
            self.assertNotIn("__SHEET__", (root / "draft/preview.html").read_text(encoding="utf8"))
            with self.assertRaises(FileExistsError):
                run(spec, source, root / "draft", draft=True)
            with self.assertRaisesRegex(ValueError, "back"):
                run(spec, source, root / "solid")
            config["back"] = [0, 0, -.2]
            spec.write_text(json.dumps(config), encoding="utf8")
            result = run(spec, source, root / "solid")
            self.assertEqual(draft["vertices_cm"], result["vertices_cm"])
            self.assertEqual(digest(root / "solid/plate.glb"), result["glb"])
            recipe = json.loads((root / "solid/plate.json").read_text(encoding="utf8"))
            self.assertEqual(recipe["parts"][0]["facets"], FACETS)
            self.assertEqual(len(recipe["parts"]), 1)

    def test_failed_export_leaves_no_partial_folder(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            spec, source, out = root / "drawing.json", root / "z.npy", root / "attempt"
            spec.write_text(json.dumps(dict(uv=UV.tolist(), facets=QUAD, back=[0, 0, -1])), encoding="utf8")
            np.save(source, U)
            with patch("lift.Assembly.export", side_effect=RuntimeError("rejected backing")):
                with self.assertRaisesRegex(RuntimeError, "rejected backing"):
                    run(spec, source, out)
            self.assertFalse(out.exists())
            self.assertEqual(set(root.iterdir()), {spec, source})

    def test_checkpoint_provenance(self):
        try:
            import torch
            from field import network
        except ModuleNotFoundError as e:
            self.skipTest(str(e))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            rgb = np.full((19, 17, 3), 171, dtype=np.uint8)
            mask = np.ones(rgb.shape[:2], bool)
            mask[:2] = False
            model = network("context")
            with torch.no_grad():
                model.head.weight.zero_()
                model.head.bias.zero_()
                model.head.bias[4] = np.log(3)
            torch.save(model.state_dict(), root / "weights.pt")
            meta = dict(config=dict(arm="context-geometry"), weights=digest(root / "weights.pt"))
            def save():
                (root / "run.json").write_text(json.dumps(meta), encoding="utf8")
            save()
            depth, spread, ids = estimate(rgb, mask, [root])
            np.testing.assert_allclose(depth, .75 * mask)
            self.assertTrue((spread == 0).all())
            self.assertEqual(ids, [meta["weights"]])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                estimate(rgb, mask, [root, root])
            meta["weights"] = "wrong"
            save()
            with self.assertRaisesRegex(ValueError, "changed"):
                estimate(rgb, mask, [root])
            meta["config"]["arm"] = "links-mix"
            save()
            with self.assertRaisesRegex(ValueError, "context-geometry"):
                estimate(rgb, mask, [root])


if __name__ == "__main__":
    unittest.main()
