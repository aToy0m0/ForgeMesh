"""Measure signed silhouette offsets in millimeters at fixed camera stations."""
import argparse
import json
from pathlib import Path

import numpy as np

from compare import views, camera_axes
from mesh import check, load


def axis_name(direction):
    # Map glTF directions back to the right-handed authoring axes.
    x, y, z = direction
    axis = np.array([x, -z, y])
    i = int(np.argmax(abs(axis)))
    return ("+" if axis[i] > 0 else "-") + "XYZ"[i]


def profiles(view, target, ids, names, columns=False, band=1):
    """Each occupied scan line contributes two outer edges, never a filled mask."""
    check(type(band) is int and band > 0, "expected positive integer band size")
    check(target.ndim == 2 and ids.shape == target.shape, "mask shape mismatch")
    right, down, _ = camera_axes(view)
    u, v = np.broadcast_to(np.asarray(view["px_per_unit"], float), (2,)) / 100
    x, y = view["origin"]
    if columns:
        target, ids = target.T, ids.T
        u, v, x, y = v, u, y, x
        right, down = down, right
    check(np.isfinite([u, v, x, y]).all() and min(u, v) > 0, "invalid calibration")
    actual = ids >= 0
    common_rows = target.any(1) & actual.any(1)
    rows = np.flatnonzero(common_rows)
    target_only = target.any(1) & ~actual.any(1)
    mesh_only = actual.any(1) & ~target.any(1)

    def edge(mask, reverse):
        return mask.shape[1]-1-mask[:, ::-1].argmax(1) if reverse else mask.argmax(1)

    def measure(reverse):
        reference = edge(target, reverse)[rows]
        mesh = edge(actual, reverse)[rows]
        outward = 1 if reverse else -1
        delta = (mesh-reference) * outward / u
        owners = ids[rows, mesh]
        groups = []
        # Fixed bins are anchored to the image origin, including empty scan lines.
        breaks = np.flatnonzero(np.diff(rows // band)) + 1
        for index in np.split(np.arange(len(rows)), breaks):
            if not len(index):
                continue
            s = rows[index]
            counts = np.bincount(owners[index])
            check(len(counts) <= len(names), "unrecognized node")
            worst = index[abs(delta[index]).argmax()]
            pixel = [int(mesh[worst]), int(rows[worst])]
            groups.append(dict(
                station_cm=round(float((s.mean()+.5-y)/v), 4),
                samples=len(index),
                median_mm=round(float(np.median(delta[index])*10), 4),
                peak_mm=round(float(delta[worst]*10), 4),
                peak_pixel=pixel[::-1] if columns else pixel,
                peak_node=names[owners[worst]],
                edge_nodes={names[i]:int(counts[i]) for i in counts.argsort()[::-1] if counts[i]}))
        return dict(outward=axis_name(outward*right), bands=groups,
                    mean_abs_mm=round(float(abs(delta).mean()*10), 4) if len(rows) else None)

    return dict(station_axis=axis_name(down), band_px=band,
                target_only_lines=np.flatnonzero(target_only).tolist(),
                mesh_only_lines=np.flatnonzero(mesh_only).tolist(),
                first=measure(False), last=measure(True))


def contours(source, config, band=1):
    doc, data = load(source)
    names = [n.get("name", str(i)) for i,n in enumerate(doc["nodes"])]
    result = []
    for view, report, target, ids, _ in views(doc, data, config):
        result.append(dict(report=report,
            reference_clipped=bool(target[[0,-1]].any() or target[:,[0,-1]].any()),
            rows=profiles(view, target, ids, names, False, band),
            columns=profiles(view, target, ids, names, True, band)))
    check(result, "expected at least one view")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--band", type=int, default=1, help="scan lines per bin")
    args = parser.parse_args()
    result = contours(args.source, args.config, args.band)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps([item["report"] for item in result]))
