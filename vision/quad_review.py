"""Optional libigl checks for recipe quads before triangulation."""
import argparse
import json
from pathlib import Path

import igl
import numpy as np


def _vertices(data, ndim):
    values = np.asarray(data)
    if values.ndim != ndim or values.shape[-1] != 3 or values.dtype.kind not in "ifu":
        raise ValueError("expected numeric XYZ coordinates")
    points = values.astype(np.float64)
    if not np.isfinite(points).all():
        raise ValueError("non-finite coordinates")
    return points


def _quads(part):
    if "sections" in part:
        rings = _vertices(part["sections"], 3)
        loop = part.get("loop", False)
        rows, width, _ = rings.shape
        if not isinstance(loop, bool) or rows < (3 if loop else 2) or not 3 <= width <= 512:
            raise ValueError("invalid sections or loop")
        for band in range(rows if loop else rows - 1):
            a, b = rings[band], rings[(band + 1) % rows]
            for i in range(width):
                j = (i + 1) % width
                yield dict(band=band, position=i), (a[i], a[j], b[j], b[i])
        return

    points = _vertices(part.get("points"), 2)
    facets = part.get("facets")
    if not isinstance(facets, list):
        raise ValueError("expected a list of facets")
    for number, face in enumerate(facets):
        if (not isinstance(face, list) or len(face) < 3
                or any(type(i) is not int or not 0 <= i < len(points) for i in face)
                or len(set(face)) != len(face)):
            raise ValueError(f"invalid facet {number}")
        if len(face) == 4:
            yield dict(facet=number), points[face]


def _measure(vertices, faces):
    # Normalize each quad independently so area tests are scale-independent.
    local = vertices - vertices[:, :1]
    scale = np.max(np.abs(local), axis=(1, 2))
    local /= np.where(scale > 0, scale, 1)[:, None, None]
    ac = local[:, 2]
    bd = local[:, 3] - local[:, 1]
    edges = np.roll(local, -1, axis=1) - local
    normals = np.cross(edges, np.roll(edges, -1, axis=1))
    areas = np.linalg.norm(normals, axis=2)
    diagonal_area = np.linalg.norm(np.cross(ac, bd), axis=1)
    invalid = (areas.min(axis=1) <= 1e-12) | (diagonal_area <= 1e-12)
    if invalid.any():
        raise ValueError(f"degenerate quad {faces[np.flatnonzero(invalid)[0]]}")

    # Opposite corners give the two triangle normals for each possible split.
    normals /= areas[:, :, None]
    u, v = normals[:, :2], normals[:, 2:]
    sine = np.linalg.norm(np.cross(u, v), axis=2)
    cosine = (u * v).sum(axis=2)
    angles = np.degrees(np.arctan2(sine, cosine)).max(axis=1)
    indices = np.arange(local.shape[0] * 4, dtype=np.int64).reshape(-1, 4)
    ratios = np.abs(igl.quad_planarity(local.reshape(-1, 3), indices))
    mean_length = (np.linalg.norm(ac, axis=1) + np.linalg.norm(bd, axis=1)) / 2
    gaps = ratios * mean_length * scale * 10
    if not np.isfinite([ratios, gaps, angles]).all():
        raise ValueError("non-finite quad measurement")
    for face, ratio, gap, angle in zip(faces, ratios, gaps, angles):
        face.update(ratio=float(ratio), gap_mm=float(gap), angle_deg=float(angle))


def review(recipe):
    """Measure section bands and four-index facets in centimeters, excluding caps.

    All face locations are zero-based. Gap is the distance between diagonal
    lines in mm. Angle is the larger normal deviation across the two splits.
    """
    if not isinstance(recipe, dict) or not isinstance(recipe.get("parts"), list):
        raise ValueError("expected a recipe with parts")
    faces, vertices = [], []
    for part in recipe["parts"]:
        if not isinstance(part, dict) or not isinstance(part.get("id"), str):
            raise ValueError("expected part with a string id")
        for location, quad in _quads(part):
            faces.append(dict(part=part["id"], **location))
            vertices.append(quad)
    if faces:
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                _measure(np.asarray(vertices), faces)
        except FloatingPointError as error:
            raise ValueError("quad coordinates exceed numerical range") from error
    return dict(quads=len(faces), faces=faces,
                max_ratio=max((f["ratio"] for f in faces), default=0.0),
                max_gap_mm=max((f["gap_mm"] for f in faces), default=0.0),
                max_angle_deg=max((f["angle_deg"] for f in faces), default=0.0))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("recipe", type=Path)
    cli.add_argument("output", type=Path, help="new JSON report")
    args = cli.parse_args(argv)
    try:
        report = review(json.loads(args.recipe.read_text(encoding="utf-8-sig")))
        data = json.dumps(report, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(data + "\n")
    except (ValueError, OSError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
