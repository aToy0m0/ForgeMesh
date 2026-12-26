"""Fit one shared ForgeMesh recipe to two or more calibrated silhouettes."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from alignment import Bindings, Fitter, _rim
from mask_review import measure, overlay
from reprojection import version
from inspect_mesh import inspect
from studio import Scene


def _stamp():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def _export(recipe, output):
    exe = Path(__file__).resolve().parents[1] / "forge.exe"
    proc = subprocess.run([exe, recipe, output], capture_output=True)
    if proc.returncode:
        raise ValueError("ForgeMesh export failed: " + (proc.stdout + proc.stderr).decode(errors="replace")[:300])


class RejectedStep(ValueError):
    """A measured geometry or image regression in an otherwise usable fit."""


def _audit(before, after):
    """Reject new geometry faults. Existing assembly contacts can persist."""
    if before["topology"]:
        raise ValueError("source topology check failed")
    if after["topology"]:
        raise RejectedStep("fitted topology check failed")
    islands = {part: i for i, group in enumerate(after["components"]) for part in group}
    if any(len({islands[p] for p in old}) != 1 for old in before["components"]):
        raise RejectedStep("the fit split a connected component")
    if set(map(tuple, after["enclosed"])) - set(map(tuple, before["enclosed"])):
        raise RejectedStep("the fit enclosed a part")

    def pairs(data, kind=None):
        return {tuple(sorted(c[:2])) for c in data["contacts"] if kind is None or c[2] == kind}

    changed = pairs(after, 2) - pairs(before, 2)
    if changed - pairs(before):
        raise RejectedStep("previously separated parts now intersect")
    return dict(before=before["summary"], after=after["summary"],
                new_crossings_within_tolerance=sorted(changed))


def _score(file, views):
    scene = Scene(file)
    scores = []
    for i, (camera, target) in enumerate(views):
        rgb, maps = scene.render(**camera, size=target.shape[::-1], rays=0, capture=True)
        hit = maps["triangle"] >= 0
        _rim(hit)
        scores.append(measure(target, hit))
        prefix = file.parent / f"{file.stem}-{i:02d}"
        rgb.save(prefix.with_suffix(".png"))
        Image.fromarray(overlay(target, hit)).save(prefix.with_name(prefix.name + "-delta.png"))
    return scores


def _masks(file, cameras):
    views = []
    with np.load(file, allow_pickle=False) as archive:
        if (not 2 <= len(cameras) <= 16 or len(archive.files) != len(cameras)
                or set(archive.files) != set(cameras)):
            raise ValueError("provide one mask per camera for 2 to 16 views")
        for name, camera in cameras.items():
            mask = archive[name]
            if (mask.ndim != 2 or min(mask.shape) < 16 or max(mask.shape) > 4096 or
                    mask.dtype not in (bool, np.uint8) or mask.max() > 1):
                raise ValueError("expected H x W bool or 0/1 uint8 masks, 16 to 4096 pixels per side")
            views.append((camera, mask.astype(bool, copy=False)))
    return views


def align(source, blocks, cameras, masks, output, *, landmarks=None, **options):
    """Export a checked pair and a JST-stamped report to a new directory."""
    start = _stamp()
    if output.exists():
        raise FileExistsError(output)
    files = dict(source=source, blocks=blocks, cameras=cameras, masks=masks)
    if landmarks is not None:
        files["landmarks"] = landmarks
    hashes = {key: sha256(path.read_bytes()).hexdigest() for key, path in files.items()}

    def read(path):
        return json.loads(path.read_text(encoding="utf8"))

    rig = Bindings(read(source), read(blocks))
    calibration = read(cameras)
    if not isinstance(calibration, dict):
        raise ValueError("expected a mapping from view names to cameras")
    views = _masks(masks, calibration)
    guides = read(landmarks) if landmarks is not None else {}
    if not isinstance(guides, dict) or set(guides) - set(calibration):
        raise ValueError("unknown landmark view")
    ordered = [guides.get(k, []) for k in calibration]
    if not all(isinstance(group, list) for group in ordered):
        raise ValueError("expected one list of landmarks per view")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp) / "pair"
        folder.mkdir()
        (folder / ".gitignore").write_text("*\n", encoding="utf8")
        original, fitted = folder / "before.glb", folder / "after.glb"
        original.with_suffix(".json").write_bytes(source.read_bytes())
        _export(original.with_suffix(".json"), original)
        engine = Fitter(original, rig)
        path = engine.fit(views, landmarks=ordered, **options)
        baseline = inspect(original)
        before = _score(original, views)
        # A good silhouette can hide a collision. Only measured regressions
        # trigger another candidate. Export and calibration errors propagate.
        path["rejected"] = []
        candidates = [(i, row) for i, row in enumerate(path["history"]) if row["eligible"]]
        for i, chosen in sorted(candidates, key=lambda t: -t[1]["iou"]):
            model = rig.apply(chosen["controls"])
            fitted.with_suffix(".json").write_text(json.dumps(model, allow_nan=False), encoding="utf8")
            _export(fitted.with_suffix(".json"), fitted)
            try:
                checks = _audit(baseline, inspect(fitted))
                after = _score(fitted, views)
                if any(a["iou"] < b["iou"] for a, b in zip(after, before)):
                    raise RejectedStep("a re-exported view regressed")
                if any(abs(a["iou"] - b["iou"]) > .0005 for a, b in zip(after, chosen["views"])):
                    raise ValueError("export does not reproduce fitted silhouettes")
            except RejectedStep as error:
                if i == 0:
                    raise
                path["rejected"].append(dict(step=i, reason=str(error)))
                continue
            path["selected"] = i
            break
        else:
            raise ValueError("no eligible iteration including the original")
        report = dict(start=start, end=_stamp(), ceres=version(), cameras=calibration,
                      view_order=list(calibration), inputs=hashes, options=options,
                      landmark_counts=list(map(len, ordered)), fit=path, checks=checks,
                      before=before, after=after,
                      outputs={p.name: sha256(p.read_bytes()).hexdigest()
                               for p in folder.iterdir() if p.suffix in (".glb", ".json", ".png")})
        (folder / "fit.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")
        folder.rename(output)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "blocks", "cameras", "masks", "output"):
        cli.add_argument(key, type=Path)
    cli.add_argument("--landmarks", type=Path)
    cli.add_argument("--iterations", type=int, default=12)
    cli.add_argument("--samples", type=int, default=480)
    cli.add_argument("--huber-px", type=float, default=7.)
    cli.add_argument("--prior-px", type=float, default=32.)
    cli.add_argument("--angle-px", type=float, default=0.)
    cli.add_argument("--tangent-weight", type=float, default=1.)
    report = align(**vars(cli.parse_args()))
    print("Ceres", report["ceres"], "selected step", report["fit"]["selected"])
    for row in report["fit"]["rejected"]:
        print("Rejected step", row["step"], row["reason"])
    if not report["fit"]["selected"]:
        print("No verified improvement. Retained the rest shape.")
    for name, a, b in zip(report["view_order"], report["before"], report["after"]):
        print(f"{name}  IoU {a['iou']:.4f} -> {b['iou']:.4f}")
    print("New crossing flags among previous contacts:",
          len(report["checks"]["new_crossings_within_tolerance"]))


if __name__ == "__main__":
    main()
