"""Fit linked solid movements to multiple silhouettes with fixed cameras."""
from copy import deepcopy
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.spatial import cKDTree

from mask_review import _boundary, measure
from reprojection import solve

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inspect_mesh import solids
from mesh import load
from studio import Scene


class Bindings:
    """One affine transform per block keeps planar faces on the same plane."""

    def __init__(self, recipe, blocks):
        self.source = recipe
        self.parts = {}
        self.pivots = {}
        self.names = sorted({name for b in blocks for name in b["effects"]})
        if not 1 <= len(self.names) <= 96 or not all(isinstance(n, str) and n for n in self.names):
            raise ValueError("expected 1 to 96 named shape controls")
        if len(blocks) > len(recipe["parts"]):
            raise ValueError("too many blocks")
        self.delta = np.zeros((1+len(blocks), 3, len(self.names), 4))
        # Block zero is fixed. Translations and recipe vertices are in cm.
        for index, block in enumerate(blocks, 1):
            if not block["parts"] or not block["effects"] or set(block) - {"parts", "pivots", "effects"}:
                raise ValueError("expected parts, effects and optional pivots")
            for field, table in (("parts", self.parts), ("pivots", self.pivots)):
                for label in block.get(field, []):
                    if label in table:
                        raise ValueError(f"duplicate {field} binding: {label}")
                    table[label] = index
            for name, effect in block["effects"].items():
                a = np.asarray(effect, dtype=float)
                if a.shape != (3, 4) or not np.isfinite(a).all():
                    raise ValueError("expected a finite 3 x 4 affine change")
                self.delta[index, :, self.names.index(name)] = a
        if set(self.pivots) - {g["name"] for g in recipe["groups"]}:
            raise ValueError("unknown group pivot")
        if set(self.parts) - {p["id"] for p in recipe["parts"]}:
            raise ValueError("unknown solid")
        if not all(("sections" in p) != ("points" in p) for p in recipe["parts"]):
            raise ValueError("use sections or explicit point meshes")

    def transforms(self, x):
        if np.shape(x) != (len(self.names),) or not np.all(np.abs(x) <= 1):
            raise ValueError("invalid normalized control values")
        a = np.eye(3, 4) + np.einsum("gikj,k->gij", self.delta, x)
        if np.any(np.linalg.det(a[:, :, :3]) <= 1e-6):
            raise ValueError("a transform collapses or reflects a solid")
        return a

    def apply(self, x):
        result = deepcopy(self.source)
        transforms = self.transforms(x)

        def move(points, block):
            a = transforms[block]
            return (np.asarray(points) @ a[:, :3].T + a[:, 3]).tolist()

        for part in result["parts"]:
            if part["id"] in self.parts:
                key = "sections" if "sections" in part else "points"
                index = self.parts[part["id"]]
                part[key] = move(part[key], index)
                if key == "points":
                    part["back"] = (transforms[index, :, :3] @ part["back"]).tolist()
        for group in result["groups"]:
            if group["name"] in self.pivots:
                group["pivot"] = move(group["pivot"], self.pivots[group["name"]])
        return result


def _rim(mask):
    if (mask.ndim != 2 or mask.dtype != bool or not mask.any() or
            mask[[0, -1]].any() or mask[:, [0, -1]].any()):
        raise ValueError("expected a nonempty boolean silhouette inside the image border")
    return np.argwhere(_boundary(mask))[:, ::-1]


def _features(mask, rim, angle_px):
    if not angle_px:
        return rim
    # Distinguish opposite sides of narrow slots and rods.
    blurred = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 3.)
    gradient = np.stack([cv2.Sobel(blurred, -1, 1, 0), cv2.Sobel(blurred, -1, 0, 1)], axis=-1)
    g = gradient[rim[:, 1], rim[:, 0]]
    g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1.e-5)
    return np.column_stack((rim, angle_px*g))


def _pairs(hit, reference, samples, angle_px):
    """Pair visible contour pixels and reference pixels in both directions."""
    h, r = _rim(hit), _rim(reference)
    a = np.linspace(0, len(h)-1, min(samples, len(h)), dtype=int)
    b = np.linspace(0, len(r)-1, min(samples, len(r)), dtype=int)
    hf, rf = _features(hit, h, angle_px), _features(reference, r, angle_px)
    return (np.vstack([h[a], h[cKDTree(hf).query(rf[b])[1]]]),
            np.vstack([r[cKDTree(rf).query(hf[a])[1]], r[b]]))


def _observations(maps, triangle_blocks, motion, inverse, xy):
    """Unproject fragments, recover rest points and project their entire control basis."""
    y, x = xy[:, 1], xy[:, 0]
    groups = triangle_blocks[maps["triangle"][y, x]]
    depth = maps["depth"][y, x].astype(float)
    axes = maps["axes"]
    scale = maps["scale"]
    inv_distance = 1. / maps["distance"] if "distance" in maps else 0.
    center = np.array(maps["triangle"].shape[::-1]) * .5
    offset = (xy + .5 - center) * ((1. - depth * inv_distance) / scale)[:, None]
    local = np.column_stack([offset, depth]) @ axes
    moved = (local + maps["center"]) * 100.
    rest = np.einsum("nij,nj->ni", inverse[groups, :, :3], moved) + inverse[groups, :, 3]
    return _project(maps, motion, groups, rest)


def _project(maps, motion, groups, rest):
    center = np.array(maps["triangle"].shape[::-1]) * .5
    inv_distance = 1. / maps["distance"] if "distance" in maps else 0.
    basis = np.einsum("nikj,nj->nik", motion[groups], np.column_stack([rest, np.ones(len(rest))]))
    world = np.concatenate([(rest / 100. - maps["center"])[:, :, None], basis / 100.], axis=2)
    rows = maps["axes"] @ world
    rows[:, 2] *= -inv_distance
    rows[:, 2, 0] += 1.
    rows[:, :2] = rows[:, :2] * maps["scale"] + center[None, :, None] * rows[:, 2:3]
    return rows


def _landmarks(maps, bindings, guides):
    labels = [g["part"] for g in guides]
    if not all(label in bindings.parts for label in labels):
        raise ValueError("landmark must refer to a bound part")
    groups = np.array([bindings.parts[label] for label in labels])
    rest = np.asarray([g["cm"] for g in guides], dtype=float)
    target = np.asarray([g["pixel"] for g in guides], dtype=float)
    weights = np.asarray([g.get("weight", 1.) for g in guides], dtype=float)
    if (rest.shape != (len(guides), 3) or target.shape != (len(guides), 2) or
            weights.shape != (len(guides),) or not np.all((weights > 0) & (weights <= 1e4)) or
            not np.isfinite(rest).all() or not np.all(target >= 0) or
            not np.all(target < maps["triangle"].shape[::-1])):
        raise ValueError("invalid 3D landmark, target pixel or weight")
    return _project(maps, bindings.delta, groups, rest), target, weights


class Fitter:
    def __init__(self, glb, bindings):
        self.bindings = bindings
        buffers = load(glb)
        self.scene = Scene(buffers)
        by_name = bindings.parts
        # Both iterators follow the same primitives in world order.
        lengths = [(label, len(t)) for label, _, t, _ in solids(*buffers)]
        if sorted(label for label, _ in lengths) != sorted(p["id"] for p in bindings.source["parts"]):
            raise ValueError("GLB does not contain the recipe solid names")
        self.ids = np.concatenate([np.full(n, by_name.get(label, 0), dtype=int)
                                   for label, n in lengths])
        if len(self.ids) != len(self.scene.triangles):
            raise ValueError("solid labels do not cover the entire model")
        self.rest = self.scene.triangles[:, :, :3].astype(float) * 100.

    def _move(self, x):
        a = self.bindings.transforms(x)
        linear = a[:, :, :3]
        shift = a[:, :, 3]
        self.scene.triangles[:, :, :3] = (
            self.rest @ linear[self.ids].transpose(0, 2, 1) + shift[self.ids, None]) / 100.
        undo = np.linalg.inv(linear)
        return np.concatenate([undo, -undo @ shift[:, :, None]], axis=2)

    def fit(self, views, *, iterations=12, samples=480, huber_px=7., prior_px=32.,
            angle_px=0., tangent_weight=1., landmarks=None):
        """Alternate visible correspondences and a joint bounded Ceres solve.

        The mutable scene is for visibility only. Rebuild the recipe for final
        shading, normals and verification. No camera variables enter the solve.
        """
        if not 0 <= angle_px <= 256 or not 0 < tangent_weight <= 1:
            raise ValueError("invalid contour orientation weight")
        if not 2 <= len(views) <= 16 or not 1 <= iterations <= 60 or not 16 <= samples <= 1024:
            raise ValueError("invalid numbers of views, iterations or samples")
        guides = [[] for _ in views] if landmarks is None else landmarks
        if len(guides) != len(views) or sum(map(len, guides)) + 2*samples*len(views) > 32768:
            raise ValueError("one list per view and at most 32768 combined observations")
        for camera, reference in views:
            if not {"eye", "up", "center", "scale"} <= camera.keys() or (
                    camera.keys() - {"eye", "up", "center", "scale", "distance"}):
                raise ValueError("a fixed calibrated camera is required")
            if any(camera[key] is None for key in camera):
                raise ValueError("automatic framing is not supported")
            _rim(reference)
        x = np.zeros(len(self.bindings.names))
        best, history = None, []
        for step in range(iterations+1):
            inverse = self._move(x)
            rows, targets, scores, weights, distances = [], [], [], [], []
            for (camera, reference), marks in zip(views, guides):
                _, maps = self.scene.render(**camera, size=reference.shape[::-1],
                                            capture=True, rays=0, threads=1)
                hit = maps["triangle"] >= 0
                xy, target = _pairs(hit, reference, samples, angle_px)
                coeff = _observations(maps, self.ids, self.bindings.delta, inverse, xy)
                uv = target + .5
                if tangent_weight < 1.:
                    # A slide along a straight edge is less informative than motion across it.
                    normal = _features(reference, target, 1.)[:, 2:]
                    tangent = np.column_stack((-normal[:, 1], normal[:, 0]))
                    metric = np.stack([normal, tangent_weight*tangent], axis=1)
                    coeff[:, :2] = metric @ coeff[:, :2]
                    uv = np.einsum("nij,nj->ni", metric, uv)
                rows.append(coeff)
                targets.append(uv)
                weights.append(np.ones(len(xy)))
                if marks:
                    coeff, uv, importance = _landmarks(maps, self.bindings, marks)
                    positions = coeff @ np.r_[1., x]
                    if not np.all(positions[:, 2] > 1.e-8):
                        raise ValueError("a landmark is behind the camera")
                    distances.extend(np.linalg.norm(positions[:, :2] / positions[:, 2:] - uv, axis=1))
                    rows.append(coeff)
                    targets.append(uv)
                    weights.append(importance)
                scores.append(measure(reference, hit))
            iou = float(np.mean([s["iou"] for s in scores]))
            history.append(dict(controls=x.tolist(), iou=iou, views=scores))
            if distances:
                history[-1]["landmark_px"] = float(np.mean(distances))
            # Keep the original when an apparent mean gain harms another view.
            eligible = all(a["iou"] >= b["iou"] for a, b in zip(scores, history[0]["views"]))
            if distances:
                eligible &= history[-1]["landmark_px"] <= history[0]["landmark_px"]
            history[-1]["eligible"] = bool(eligible)
            if best is None or (eligible and iou > history[best]["iou"]):
                best = step
            if step == iterations:
                break
            proposal, stats = solve(np.vstack(rows), np.vstack(targets), x,
                                    weights=np.concatenate(weights),
                                    huber_px=huber_px, prior_px=prior_px)
            history[-1]["solve"] = stats
            if np.max(np.abs(proposal-x)) < 1.e-5:
                break
            x = proposal
        return dict(names=self.bindings.names, selected=best, history=history)
