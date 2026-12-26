"""Regression tests and a small asset-free example for align.py."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from align import align, _audit, _masks, RejectedStep
from alignment import Bindings, Fitter
from parts import Assembly
from reprojection import version
from studio import Scene


def example(folder):
    """Create a chamfered case, a wider and taller target and four views."""
    folder.mkdir(parents=True)
    def model(size):
        case = Assembly()
        case.material("shell", "99B5BB")
        case.group("Case")
        case.block("Cover", "shell", [0, 0, 0], size, bevel=3, corner=8)
        return case
    source = model([120, 80, 60])
    source.export(folder / "source")
    model([138, 96, 72]).export(folder / "target")
    controls = {}
    for i, name in enumerate(("length", "width", "height")):
        controls[name] = np.zeros((3, 4))
        controls[name][i, i] = .3
    blocks = [dict(parts=["Case_Cover"], pivots=["Case"],
                   effects={k: a.tolist() for k, a in controls.items()})]
    cameras = {}
    scene = Scene(folder / "target.glb")
    masks = {}
    for name, eye in [("front", [1, 0, 0]), ("side", [0, 1, 0]),
                      ("back", [-1, 0, 0]), ("top", [0, 0, 1])]:
        camera = dict(eye=eye, up=[1, 0, 0] if eye[2] else [0, 0, 1],
                      center=[0, 0, 0], scale=120)
        if not eye[2]:
            camera["distance"] = 6
        cameras[name] = camera
        _, maps = scene.render(**camera, size=(256, 224), rays=0, capture=True)
        masks[name] = maps["triangle"] >= 0
    # Top looks down on XY. Screen right is -Y and down is -X.
    marks = dict(top=[dict(part="Case_Cover", cm=[60, 0, 0], pixel=[128, 29.2], weight=20)])
    for name, obj in [("blocks", blocks), ("cameras", cameras), ("landmarks", marks)]:
        (folder / (name + ".json")).write_text(json.dumps(obj, indent=2), encoding="utf8")
    np.savez_compressed(folder / "masks.npz", **masks)
    return source.definition(), blocks, cameras


class AlignmentTest(unittest.TestCase):
    def test_general_affine_change_preserves_fold(self):
        case = Assembly()
        case.group("Cap", pivot=[1, 2, 3])
        case.fold("Plate", "steel", [[0, 0, 0], [3, 0, 0], [3, 4, 0], [0, 4, 0]],
                  [[0, 1, 2, 3]], [0, 0, -2])
        effect = [[0, .2, 0, 2], [0, 0, 0, 0], [0, 0, .25, 1]]
        block = dict(parts=["Cap_Plate"], pivots=["Cap"], effects=dict(size=effect))
        rig = Bindings(case.definition(), [block])
        moved = rig.apply([1.])
        np.testing.assert_allclose(moved["groups"][0]["pivot"], [3.4, 2, 4.75])
        plate = moved["parts"][0]
        self.assertEqual(plate["back"], [0., 0., -2.5])
        self.assertEqual(plate["facets"], [[0, 1, 2, 3]])
        self.assertEqual(case.parts[0]["points"][0], [0, 0, 0])
        self.assertEqual(plate["points"][0], [2, 0, 1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            Bindings(case.definition(), [dict(block, parts=["Cap_Plate"]*2)])
        with self.assertRaisesRegex(ValueError, "unknown solid"):
            Bindings(case.definition(), [dict(block, parts=["Missing"])])
        block["effects"] = {"flip": (-2 * np.eye(3, 4)).tolist()}
        with self.assertRaisesRegex(ValueError, "reflects"):
            Bindings(case.definition(), [block]).apply([1])

    def test_geometry_guards(self):
        a = dict(topology={}, contacts=[], enclosed=[], summary={}, components=[["x", "y"]])
        for message, change in (("topology", dict(topology={"x": ["collapsed"]})),
                                ("enclosed", dict(enclosed=[["x", "y"]])),
                                ("split", dict(components=[["x"], ["y"]])),
                                ("intersect", dict(contacts=[["x", "y", 2, 0, True]]))):
            with self.assertRaisesRegex(ValueError, message):
                _audit(a, dict(a, **change))
        saved = _audit(dict(a, contacts=[["x", "y", 1, 0, True]]),
                       dict(a, contacts=[["y", "x", 2, 0, True]]))
        self.assertEqual(saved["new_crossings_within_tolerance"], [("x", "y")])

    def test_calibration_and_mask_checks(self):
        with TemporaryDirectory() as temp:
            p = Path(temp) / "example"
            source, controls, cameras = example(p)
            rig = Bindings(source, controls)
            fitter = Fitter(p / "source.glb", rig)
            file = p / "masks.npz"
            views = _masks(file, cameras)
            with self.assertRaisesRegex(ValueError, "mask per camera"):
                _masks(file, dict(cameras, extra={}))
            with self.assertRaisesRegex(ValueError, "automatic framing"):
                fitter.fit([(dict(c, scale=None), m) for c, m in views])
            with self.assertRaisesRegex(ValueError, "silhouette"):
                fitter.fit([(c, np.zeros_like(m)) for c, m in views])
            with self.assertRaisesRegex(ValueError, "bound part"):
                fitter.fit(views, landmarks=[[{"part": "wrong"}], [], [], []])
            with self.assertRaisesRegex(ValueError, "uint8"):
                np.savez(file, **{n: np.ones((32, 32), np.uint8)*255 for n in cameras})
                _masks(file, cameras)

    def test_matching_contours_are_unchanged(self):
        self.require_ceres()
        with TemporaryDirectory() as temp:
            p = Path(temp) / "example"
            _, blocks, cameras = example(p)
            target = json.loads((p / "target.json").read_text(encoding="utf8"))
            fitter = Fitter(p / "target.glb", Bindings(target, blocks))
            result = fitter.fit(_masks(p / "masks.npz", cameras))
            self.assertEqual(result["selected"], 0)
            self.assertEqual(result["history"][0]["iou"], 1.)

    def require_ceres(self):
        try:
            version()
        except FileNotFoundError as e:
            self.skipTest(str(e))

    def test_ranked_candidates(self):
        self.require_ceres()
        with TemporaryDirectory() as temp:
            p = Path(temp) / "example"
            example(p)
            args = (p / "source.json", p / "blocks.json", p / "cameras.json", p / "masks.npz")
            tested = []

            def reject_first(a, b):
                tested.append(b)
                if len(tested) == 1:
                    raise RejectedStep("first candidate is unsafe")
                return _audit(a, b)

            with patch("align._audit", side_effect=reject_first):
                r = align(*args, p / "second", iterations=6, prior_px=8)["fit"]
            order = sorted((k for k, v in enumerate(r["history"]) if v["eligible"]),
                           key=lambda k: -r["history"][k]["iou"])
            self.assertEqual(r["selected"], order[1])
            self.assertEqual(r["rejected"], [{"step": order[0], "reason": "first candidate is unsafe"}])
            with patch("align._audit", side_effect=ValueError("broken source")):
                with self.assertRaisesRegex(ValueError, "broken source"):
                    align(*args, p / "failed", iterations=1)
            self.assertFalse((p / "failed").exists())

    def test_fit_and_rebuild(self):
        self.require_ceres()
        with TemporaryDirectory() as temp:
            p = Path(temp) / "example"
            example(p)
            args = (p / "source.json", p / "blocks.json", p / "cameras.json", p / "masks.npz", p / "out")
            report = align(*args, landmarks=p / "landmarks.json", iterations=15, prior_px=8,
                           angle_px=4, tangent_weight=.7)
            chosen = report["fit"]["selected"]
            self.assertGreater(chosen, 0)
            self.assertEqual(report["landmark_counts"], [0, 0, 0, 1])
            self.assertTrue(report["end"].endswith("+09:00"))
            for a, b in zip(report["before"], report["after"]):
                self.assertGreater(b["iou"], a["iou"] + .18)
                self.assertGreater(b["iou"], .96)
                self.assertLess(b["contour_mean_px"], 1.2)
            self.assertTrue((args[-1] / "after-03-delta.png").is_file())
            self.assertEqual((args[-1] / "before.json").read_bytes(), args[0].read_bytes())
            with self.assertRaises(FileExistsError):
                align(*args)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--example":
        example(Path(sys.argv[2]))
    else:
        unittest.main()
