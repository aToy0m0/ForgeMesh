"""Synthetic orthographic checks. Run directly with Python and NumPy."""

import unittest

import numpy as np

from shell_fit import fit_sections


TAPER = np.array([[-29, -23, 20, -20, 28, 6.2], [25, -9, 19, -12, 16, 2.6]])
FOLDS = np.array([
    [-30, -14, 23, -18, 20, 2.8],
    [-24, -21, 27, -23, 24, 5.4],
    [3, -20, 28, -23, 24, 5.4],
    [19, -11, 14, -21, 16, 3.1],
    [26, -11, 14, -21, 16, 3.1],
])


def render(sections, views, scale=200, height=160, width=224):
    """Rasterize eight section vertices and their projected internal edges."""
    yaw = np.arange(views) * 360 / views
    pixel = 100 / scale
    z = (height / 2 - np.arange(height) - 0.5) * pixel
    active = (z >= sections[0, 0]) & (z <= sections[-1, 0])
    a, b, c, d, k = [np.interp(z, sections[:, 0], col) for col in sections[:, 1:].T]
    x = np.stack([a, a + k, b - k, b, b, b - k, a + k, a])
    y = np.stack([c + k, c, c, c + k, d - k, d, d, d - k])
    u = np.deg2rad(yaw[:, None, None])
    projections = (np.cos(u) * x + np.sin(u) * y) / pixel + width / 2
    lower, upper = projections.min(axis=1), projections.max(axis=1)
    centers = np.arange(width) + 0.5
    mask = active[:, None] & (centers > lower[..., None]) & (centers < upper[..., None])
    if views != 4:
        return mask, yaw, None
    links = np.zeros((views, height, width - 1), dtype=float)
    boundaries = np.arange(1, width)
    for edge in (lower + k / pixel, upper - k / pixel):
        links += active[:, None] * np.maximum(1 - np.abs(boundaries - edge[..., None]), 0)
    return mask, yaw, links


def sample(sections, z):
    return np.column_stack([np.interp(z, sections[:, 0], col) for col in sections[:, 1:].T])


class ShellFitTests(unittest.TestCase):
    def check_loft(self, sections, expected, tolerance):
        self.assertTrue(2 <= len(sections) <= 8)
        self.assertTrue(np.all(np.diff(sections[:, 0]) > 0))
        np.testing.assert_allclose(sections[[0, -1], 0], expected[[0, -1], 0], atol=0.25)
        z = np.union1d(sections[:, 0], expected[:, 0])
        np.testing.assert_allclose(sample(sections, z), sample(expected, z), atol=tolerance)

    def test_orbit(self):
        for expected in (TAPER, FOLDS):
            for count in (8, 12, 24):
                with self.subTest(count=count, sections=len(expected)):
                    mask, yaw, _ = render(expected, count)
                    result = fit_sections(mask[::-1], yaw[::-1] - 360, 200)
                    self.check_loft(result, expected, 0.65)
                    self.assertLessEqual(len(result), len(expected) + 1)

    def test_axial_controls(self):
        mask, yaw, _ = render(FOLDS, 4)
        for mode in ("box", "fixed"):
            result = fit_sections(mask, yaw, 200, mode)
            expected = FOLDS.copy()
            smaller = np.minimum(result[:, 2] - result[:, 1], result[:, 4] - result[:, 3])
            np.testing.assert_allclose(result[:, 5], 0 if mode == "box" else smaller * 0.12)
            expected[:, 5] = result[:, 5] = 0
            self.check_loft(result, expected, 0.65)

    def test_edges(self):
        for expected in (TAPER, FOLDS):
            mask, yaw, evidence = render(expected, 4)
            evidence *= 0.7
            evidence[::2, :, 111] = 1  # A stronger internal line on only one axis.
            evidence[:, 38:42] = 0  # A short gap in the crease.
            result = fit_sections(mask, yaw, 200, "edges", evidence)
            self.check_loft(result, expected, 0.65)

    def test_sparse_evidence(self):
        masks, yaw, original = render(TAPER, 4)
        rows = np.flatnonzero(masks.any(axis=(0, 2)))
        for keep in (rows[:2], rows[-3:], np.r_[rows[:2], rows[-1]]):
            cues = np.zeros_like(original)
            cues[:, keep] = original[:, keep]
            with self.assertRaisesRegex(ValueError, "coverage"):
                fit_sections(masks, yaw, 200, "edges", cues)

    def test_subpixel_clip_and_odd_frame(self):
        expected = np.array([[-11.5, -11.5, 18.5, -10.5, 11.5, 3.25],
                             [7.5, -11.5, 18.5, -10.5, 11.5, 3.25]])
        mask, yaw, evidence = render(expected, 4, scale=100, height=51, width=65)
        result = fit_sections(mask, yaw, 100, "edges", evidence)
        np.testing.assert_allclose(result, expected, atol=1e-8)

    def test_partial_orbit(self):
        mask, yaw, _ = render(TAPER, 12)
        mask[2:5] = False
        self.check_loft(fit_sections(mask, yaw, 200), TAPER, 0.65)
        mask[5:11] = False
        mask[1] = False
        with self.assertRaises(ValueError):
            fit_sections(mask, yaw, 200)
        # Three visible directions within one octant cannot separate extent
        # and clip distance, even if their trigonometric values round apart.
        mask, yaw, _ = render(TAPER, 24)
        mask[(yaw < 180) | (yaw > 210)] = False
        with self.assertRaises(ValueError):
            fit_sections(mask, yaw, 200)

    def test_thin_shell(self):
        yaw = np.arange(4) * 90
        masks = np.ones((4, 2, 2), dtype=bool)
        box = fit_sections(masks, yaw, 100, "box")
        np.testing.assert_allclose(box, [[-1, -1, 1, -1, 1, 0], [1, -1, 1, -1, 1, 0]])
        masks = np.pad(np.ones((4, 2, 3), dtype=bool), ((0, 0), (0, 0), (1, 1)))
        links = (masks[..., 1:] & masks[..., :-1]).astype(float)
        np.testing.assert_allclose(fit_sections(masks, yaw, 100, "edges", links)[:, 5], 1)

    def test_station_spacing(self):
        # Deliberately jagged, often tied profiles exercise the knot updates.
        rng = np.random.default_rng(39)
        for count in (2, 3, 4, 7, 12, 17, 32, 127):
            radii = rng.integers(6, 13, size=(2, count, 1))
            masks = np.abs(np.arange(26) - 12.5) < np.tile(radii, (2, 1, 1))
            result = fit_sections(masks, np.arange(4) * 90, 100, "box")
            self.assertLessEqual(len(result), 8)
            self.assertTrue(np.all(np.diff(result[:, 0]) >= 2))

    def test_invalid(self):
        mask, yaw, evidence = render(TAPER, 4)
        for args in (
            (mask, yaw, 200), (mask, yaw, 0, "box"), (mask, yaw, np.nan, "fixed"),
            (mask, yaw * 0, 200, "box"), (mask, yaw, 200, "unknown"),
            (mask, yaw, 200, "edges"), (mask, yaw, 200, "edges", evidence[:, :, :-1]),
            (mask, yaw, 200, "edges", evidence * np.nan),
            (mask, yaw, 200, "edges", evidence * 0),
            (mask, yaw, 200, "edges", np.ones_like(evidence)),
            (mask & False, yaw, 200, "box"), (mask[:, :1], yaw, 200, "box"),
            (mask[:, :, :1], yaw, 200, "box"),
        ):
            with self.assertRaises(ValueError):
                fit_sections(*args)


if __name__ == "__main__":
    unittest.main()
