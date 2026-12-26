import unittest

import numpy as np

from reprojection import solve, version


class ReprojectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            version()
        except FileNotFoundError as e:
            raise unittest.SkipTest(str(e)) from e

    def test_shared_point_and_perspective(self):
        rows = np.array([[[260, 100, 0], [180, 0, 80], [1, 0, .12]],
                         [[230, 0, 100], [180, -80, 0], [1, -.13, 0]],
                         [[240, 90, 0], [120, 0, -80], [1, 0, 0]]])
        expected = [.46, -.31]
        q = rows @ [1, *expected]
        start = np.zeros(2)
        x, stats = solve(rows, q[:, :2]/q[:, 2:], start, prior_px=.01)
        np.testing.assert_allclose(x, expected, atol=1e-5)
        np.testing.assert_array_equal(start, [0., 0.])
        self.assertLess(stats["final_cost"], stats["initial_cost"])
        self.assertTrue(stats["converged"])

    def test_outlier_and_box_constraint(self):
        rows = np.tile([[0, 100], [0, 0], [1, 0]], (11, 1, 1))
        pixels = np.zeros((11, 2))
        pixels[-1, 0] = 500
        x, _ = solve(rows, pixels, [0], huber_px=2)
        self.assertLess(abs(x[0]), .003)
        pixels[:, 0] = 500
        x, _ = solve(rows, pixels, [0], prior_px=1)
        self.assertAlmostEqual(x[0], 1.)

    def test_weighted_observations(self):
        rows = np.tile([[0, 10], [0, 0], [1, 0]], (2, 1, 1))
        points = [[0, 0], [8, 0]]
        x, _ = solve(rows, points, [0], weights=[1, 3], huber_px=20, prior_px=.01)
        self.assertAlmostEqual(10 * x[0], 6., delta=.001)  # pixels
        for bad in ([1], [1, 0], [1, np.nan], [1, 10001]):
            with self.assertRaisesRegex(ValueError, "weight"):
                solve(rows, points, [0], weights=bad)

    def test_reject_invalid_data(self):
        rows = [[[10, 1], [10, 2], [1, 0]]]
        for targets, start in (([[1, float("nan")]], [0]), ([[2]], [0]),
                               ([[1, 2]], [2]), ([[1, 2]], [0, 1])):
            with self.assertRaises(ValueError):
                solve(rows, targets, start)
        with self.assertRaisesRegex(ValueError, "behind"):
            solve(np.negative(rows), [[1, 2]], [0])


if __name__ == "__main__":
    unittest.main()
