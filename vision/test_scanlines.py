import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from depth_planes import _library, lift
from scanlines import scan
from lift import run, digest

Y, X = np.mgrid[-15:16, -20:21]


class SectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            _library()
        except FileNotFoundError as e:
            raise unittest.SkipTest(str(e)) from e

    def test_single_observations_and_runs(self):
        mask = np.ones((13, 17), bool)
        mask[4:9, 5:12] = False
        mask[6, 8] = True
        z = np.where(mask, 1., np.nan)
        s = scan(z, weights=mask)
        self.assertEqual(s.valid.sum(), mask.sum())
        self.assertEqual(s.rim[6, 8], 15)
        self.assertTrue(np.isnan(s.bend[6, 8]).all())
        self.assertTrue(np.isnan(s.xyz[6, 9]).all())
        self.assertEqual(s.interior.sum(), 11*15 - (5*7 + 2*5 + 2*7))
        rows, cols = s.runs(0), s.runs(1)
        for runs in (rows, cols):
            self.assertEqual(sum(b-a for _, a, b in runs), mask.sum())
        self.assertEqual(rows[rows[:, 0] == 6].tolist(), [[6, 0, 5], [6, 8, 9], [6, 12, 17]])
        self.assertEqual(cols[cols[:, 0] == 8].tolist(), [[8, 0, 4], [8, 6, 7], [8, 9, 13]])
        z[8:, :] += 40
        t = scan(z, weights=mask)
        self.assertEqual(t.height[6, 8], 1.)
        self.assertTrue(np.isnan(t.step[3, 8, 1]))

    def test_plane_and_perspective(self):
        for distance in (None, 41.):
            q = 6 + .3 * X / 2 + .46 * Y / 3
            f = 1 + q / distance if distance else 1.
            z = q / f
            s = scan(z, pixels_per_unit=[2, 3], distance=distance)
            np.testing.assert_allclose(s.xyz, np.stack([X/2, -Y/3, q], axis=2) / np.expand_dims(f, -1))
            np.testing.assert_allclose(s.height, z)
            self.assertLess(np.nanmax(abs(s.bend)), 1e-9)
            self.assertLess(np.nanmax(abs(s.step)), 1e-9)

    def test_interior_ridge_valley_and_gap(self):
        z = 10 - .5 * abs(X) + .25 * abs(Y)
        s = scan(z)
        self.assertTrue(s.interior[15, 20])
        np.testing.assert_allclose(s.bend[15, 20], np.degrees(2*np.arctan([.5, -.25])))
        np.testing.assert_allclose(s.step[15, 20], 0., atol=1e-10)
        self.assertEqual(s.height[15, 20], 10)
        t = scan(np.where(X < 0, -3., 6.), noise=.25)
        self.assertEqual(t.step[15, 20, 0], 9.)
        self.assertEqual(t.height[15, 20], 6.)
        self.assertEqual(t.height[15, 19], -3.)

    def test_noisy_interior_refines_without_inserting_edges(self):
        truth = 8 + .11 * X + .24 * Y
        sample = truth + np.random.default_rng(17).normal(0., .12, X.shape)
        spec = dict(uv=[[0, 0], [41, 0], [41, 31], [0, 31]], facets=[[0, 1, 2, 3]], huber=.65)
        s = scan(sample, radius=5, noise=.65, owner=lift(sample, **spec).owner)
        self.assertLess(np.std(s.height-truth), .75 * np.std(sample-truth))
        np.testing.assert_array_equal(s.xyz[..., 2], sample)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            drawing = root / "plane.json"
            drawing.write_text(json.dumps(spec), encoding="utf8")
            np.save(root / "z.npy", sample)
            fits = [run(drawing, root / "z.npy", root / name, draft=True, scan_radius=radius)
                    for name, radius in [("raw", None), ("cross", 5)]]
            self.assertEqual(fits[1]["facets"], spec["facets"])
            self.assertFalse(np.allclose(fits[0]["vertices_cm"], fits[1]["vertices_cm"]))
            info = fits[1]["scan"]
            self.assertEqual(info["points"], sample.size)
            self.assertEqual(info["interior_used"], 39*29)
            archive = root / "cross" / "sections.npz"
            self.assertEqual(info["sections"], digest(archive))
            with np.load(archive, allow_pickle=False) as f:
                np.testing.assert_array_equal(f["xyz_cm"], s.xyz)
                np.testing.assert_array_equal(f["filtered_cm"], s.height)
            cloud = root / "cross" / "points.ply"
            self.assertEqual(info["ply"], digest(cloud))
            header, binary = cloud.read_bytes().split(b"end_header\n", 1)
            self.assertIn(f"element vertex {sample.size}\n".encode(), header)
            np.testing.assert_array_equal(np.frombuffer(binary, dtype="<f8").reshape(-1, 3), s.xyz[s.valid])

    def test_crease_diagnostics_cross_faces_but_smoothing_does_not(self):
        uv = [[0, 0], [20.5, 0], [41, 0], [0, 31], [20.5, 31], [41, 31]]
        faces = [[0, 1, 4, 3], [1, 2, 5, 4]]
        z = 5. + .1*Y - .3*abs(X)
        raw = lift(z, uv, faces)
        s = scan(z, owner=raw.owner)
        self.assertGreater(s.bend[15, 20, 0], 30)
        np.testing.assert_allclose(s.height, z, atol=1e-12)
        filtered = lift(s.height, uv, faces, weights=s.weights)
        np.testing.assert_allclose(filtered.vertices, raw.vertices, atol=1e-10)

    def test_same_rim_different_interior_changes_corners_and_tilt(self):
        uv = [[0, 0], [41, 0], [41, 31], [0, 31]]
        faces = [[0, 1, 2, 3]]
        interior = (abs(X) < 20) & (abs(Y) < 15)
        def solve(depth):
            owners = lift(depth, uv, faces).owner
            s = scan(depth, owner=owners)
            return lift(s.height, uv, faces, weights=s.weights)
        flat = np.full_like(X, 4., dtype=float)
        slope = np.where(interior, 4. + .25*X, flat)
        a, b = solve(flat), solve(slope)
        np.testing.assert_array_equal(flat[~interior], slope[~interior])
        np.testing.assert_allclose(b.vertices[:, 2] - a.vertices[:, 2], [-5.125, 5.125, 5.125, -5.125])
        tilt = np.degrees(np.arccos(a.normals[0] @ b.normals[0]))
        self.assertAlmostEqual(tilt, np.degrees(np.arctan(.25)))
        self.assertEqual(a.facets, b.facets)

    def test_invalid_inputs(self):
        for kw in [dict(radius=0), dict(radius=33), dict(radius=2.2), dict(noise=0),
                   dict(distance=10), dict(pixels_per_unit=-1.), dict(weights=X*0),
                   dict(owner=np.zeros((2, 2), dtype=np.int32))]:
            with self.assertRaises(ValueError):
                scan(X, **kw)


if __name__ == "__main__":
    unittest.main()
