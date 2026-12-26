"""Infer a single chamfered top opening from five aligned orthographic views."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image

from shell import loft
from inspect_mesh import inspect

VIEWS = ("top", "south", "east", "north", "west")


def outline(image):
    """Look for a void in alpha first, then for a closed loop inside the top face."""
    mask = (image[:, :, 3] > 0).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(1-mask)
    holes = [j for j in range(1, count) if j != labels[0, 0] and stats[j, -1] >= 8]
    if len(holes) > 1:
        raise ValueError("Multiple openings are unsupported")
    if holes:
        binary = (labels == holes[0]).astype("u1")*255
    else:
        gray = cv2.cvtColor(image[:, :, :3], cv2.COLOR_RGB2GRAY)
        edge = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 1), 22, 40, L2gradient=True)
        edge[cv2.erode(mask, np.ones((9, 9), np.uint8)) == 0] = 0
        binary = cv2.morphologyEx(edge, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    loops = [c for c in contours if cv2.contourArea(c) > 100]
    if not loops and not holes:
        return None, False
    if len(loops) != 1:
        raise ValueError("Ambiguous top outline")
    poly = cv2.approxPolyDP(loops[0], 2., True)
    if len(poly) != 8 or not cv2.isContourConvex(poly):
        raise ValueError("Expected one convex top loop with eight vertices")
    # Each straight edge has two endpoints. Their mean reduces pixel jitter.
    points = poly[:, 0, :].astype(float)+.5
    ordered = np.sort(points, axis=0)
    low = ordered[:2].mean(axis=0)
    high = ordered[-2:].mean(axis=0)
    size = high-low
    clips = np.minimum(points-low, high-points).sum(axis=1)
    if min(size) < 24 or min(clips) < 2 or np.ptp(clips) > max(4., .05*min(size)):
        raise ValueError("Expected four equal clips on an axis-aligned rectangle")
    # Foreground contour coordinates lie at pixel centers.
    if holes:
        low -= .5
        high += .5
    mid = mask.shape[0]*.5
    clip = np.median(clips)+(.5 if holes else 0)
    return np.array([low[0]-mid, high[0]-mid, mid-high[1], mid-low[1], clip]), bool(holes)


def paired_drop(img, left, right, far, near):
    """Find a lip and a second step of opposite polarity in the central strip."""
    w = img.shape[1]
    u = (left+right+w)*.5
    half = (right-left)*.2
    x0, x1 = round(u-half), round(u+half)
    lo, hi = round(far), round(near)
    if x1-x0 < 5 or lo < 5 or hi >= w-5 or hi-lo < 12 or not 0 <= x0 < x1 <= w:
        return None
    gray = cv2.cvtColor(img[:, :, :3], cv2.COLOR_RGB2GRAY)
    line = np.median(gray[:, x0:x1], axis=1)
    jump = np.r_[0, np.diff(line)]

    def peak(a, b, weight):
        k = int(np.argmax(weight[a:b]))+a
        if weight[k] < 5:
            return None
        ids = np.arange(k-1, k+2)
        return float(np.average(ids, weights=np.maximum(0, weight[ids])))

    lip = peak(lo-3, lo+4, abs(jump))
    if lip is None:
        return None
    start = round(lip)+4
    if start >= hi-4:
        return None
    floor = peak(start, hi-4, -np.sign(jump[round(lip)])*jump)
    if floor is None:
        return None
    return dict(lip=lip, floor=floor, shift=floor-lip)


def infer(images, scale, elevation, sections):
    """Use RGBA, supplied camera calibration and estimated shell sections in cm."""
    if (images.dtype != np.uint8 or images.ndim != 4 or images.shape[0] != 5 or images.shape[3] != 4
            or not 64 <= images.shape[1] == images.shape[2] <= 2048
            or not np.isfinite(scale) or scale <= 0 or not 30 <= elevation <= 75):
        raise ValueError("Invalid camera or RGBA series")
    mask = images[:, :, :, 3] > 0
    if not mask.any(axis=(1, 2)).all() or mask[:, [0, -1]].any() or mask[:, :, [0, -1]].any():
        raise ValueError("Expected complete silhouettes with margin")
    if (sections.ndim != 2 or sections.shape[1] != 6 or not 2 <= len(sections) <= 8
            or sections.dtype.kind not in "fiu" or not np.isfinite(sections).all()
            or np.any(np.diff(sections[:, 0].astype(float)) <= 0)):
        raise ValueError("Expected ascending shell sections")
    bounds, through = outline(images[0])
    result = {"status": "no closed top edge", "evidence": []}
    if bounds is None:
        return sections, False, result
    x0, x1, y0, y1, c = bounds
    top, bottom = sections[-1, 0], sections[0, 0]
    pixels_per_cm = scale/100.
    area = bounds/pixels_per_cm
    result["opening_cm"] = area.tolist()
    if min(x1-x0, y1-y0) < 2*c+3:
        raise ValueError("Unresolved straight segments")
    if through:
        floor = bottom
        result["status"] = "through"
    else:
        # Each tuple gives horizontal limits, then distances away from the camera.
        projections = [(x0, x1, y1, y0), (y0, y1, -x0, -x1),
                       (-x1, -x0, -y0, -y1), (-y1, -y0, x1, x0)]
        angle = np.deg2rad(elevation)
        center = images.shape[1]*.5-top*pixels_per_cm*np.cos(angle)
        for img, (l, r, far, near) in zip(images[1:], projections):
            pair = paired_drop(img, l+c, r-c, center-far*np.sin(angle), center-near*np.sin(angle))
            result["evidence"].append(pair)
        shifts = np.array([s["shift"] for s in result["evidence"] if s is not None])
        if len(shifts) < 3:
            result["status"] = "no supported floor"
            return sections, False, result
        offset = np.median(shifts)
        if np.count_nonzero(abs(shifts-offset) <= 1.5) < 3:
            result["status"] = "inconsistent floor"
            return sections, False, result
        depth = float(offset/(pixels_per_cm*np.cos(angle)))
        floor = top-depth
        if floor <= bottom+2/pixels_per_cm:
            raise ValueError("Floor outside the supported Z interval")
        result.update(status="pocket", depth_mm=depth*10)
    if np.any(sections[:, 5] <= 0):
        raise ValueError("Expected chamfered rings")
    # Test the four side planes and all four clipped corners at every station.
    control = sections[sections[:, 0] >= floor]
    first = [np.interp(floor, sections[:, 0], col) for col in sections.T]
    for _, l, r, b, t, corner in np.vstack([control, first]):
        gap = np.array([area[0]-l, r-area[1], area[2]-b, t-area[3]])
        if min(gap) < 2/pixels_per_cm or min(gap[:2])+min(gap[2:])+area[-1]-corner < 2/pixels_per_cm:
            raise ValueError("Opening crosses a wall")
    return np.vstack([sections, np.r_[top, area], np.r_[floor, area]]), through, result


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def capture(model, base, output, solid=None, size=400):
    """Render one top image and four elevated views of a single part."""
    from turntable import Scene, camera, frame, catalog, isolate, load
    if output.exists():
        raise FileExistsError(output)
    if not 128 <= size <= 1024:
        raise ValueError("Use a square image between 128 and 1024 pixels")
    data = load(model)
    scene = Scene(data)
    if solid:
        available = catalog(data)[1]
        if solid not in available:
            raise ValueError("Unknown solid")
        scene, _ = isolate(scene, available[solid])
    spec = frame(scene, size, 0)
    tilt = 60
    # Reserve a margin throughout the elevated sweep.
    scale = min(spec["scale"], frame(scene, size, tilt)["scale"])
    meta = dict(size=size, scale=scale, elevation=tilt, images={},
                base=digest(base/"fit.json"), jst=now())
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        target = Path(tmp)/"capture"
        target.mkdir()
        (target/".gitignore").write_text("*\n", encoding="ascii")
        for i, tag in enumerate(VIEWS):
            eye = camera((i-1)*90, tilt) if i else [0, 0, 1]
            view = dict(eye=eye, up=None if i else [0, 1, 0], center=spec["center"],
                        scale=scale, size=(size, size), lighting="softbox", light_angle=-23)
            _, maps = scene.render(**view, capture=True, rays=0)
            color = scene.render(**view, aa=2, rays=24)
            mask = maps["triangle"] >= 0
            color.putalpha(Image.fromarray(mask.astype("u1")*255))
            file = target/(tag+".png")
            color.save(file)
            meta["images"][file.name] = digest(file)
        (target/"capture.json").write_text(json.dumps(meta, indent=2)+"\n", encoding="utf8")
        target.rename(output)
    return meta


def now():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def check_views(model, images, scale, elevation):
    """Check the complete footprint, including visible voids, after export."""
    from turntable import Scene, camera
    scene = Scene(model)
    n = images.shape[1]
    scores = []
    for i, rgba in enumerate(images):
        eye = camera((i-1)*90, elevation) if i else [0, 0, 1]
        _, maps = scene.render(eye=eye, center=[0, 0, 0], up=None if i else [0, 1, 0],
                               size=(n, n), capture=True, scale=scale, rays=0)
        pred = maps["triangle"] >= 0
        ref = rgba[:, :, 3] > 0
        score = float((pred & ref).sum() / (pred | ref).sum())
        if score < .90:
            raise ValueError(f"Check framing and the opening in {VIEWS[i]} (IoU {score:.3f})")
        scores.append(score)
    return scores


def run(folder, source, output):
    if output.exists():
        raise FileExistsError(output)
    info = json.loads((folder/"capture.json").read_text(encoding="utf8"))
    if digest(source/"fit.json") != info["base"]:
        raise ValueError("Wrong base")
    if type(info["size"]) is not int or not 64 <= info["size"] <= 2048:
        raise ValueError("Unsupported size")
    base = json.loads((source/"fit.json").read_text(encoding="utf8"))
    views = []
    for tag in VIEWS:
        path = folder/(tag + ".png")
        if digest(path) != info["images"][path.name]:
            raise ValueError("Image changed")
        with Image.open(path) as img:
            if img.mode != "RGBA" or img.size != (info["size"], info["size"]):
                raise ValueError("Expected a calibrated square cutout")
            views.append(np.asarray(img))
    images = np.stack(views)
    selected, loop, result = infer(images, info["scale"], info["elevation"], np.asarray(base["sections_cm"]))
    shape = loft(selected)
    shape.parts[0]["loop"] = loop
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        target = Path(tmp)/"result"
        target.mkdir()
        (target/".gitignore").write_text("*\n", encoding="ascii")
        shape.export(target/"shell")
        glb = target/"shell.glb"
        audit = inspect(glb)["summary"]
        if audit["topology_issues"] or audit["solids"] != 1:
            raise ValueError("Topology check failed")
        scores = check_views(glb, images, info["scale"], info["elevation"])
        result.update(jst=now(), glb=digest(glb), recipe=digest(target/"shell.json"),
                      audit=audit, input_iou=scores, evidence_digest=digest(folder/"capture.json"))
        (target/"result.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8")
        target.rename(output)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    snap = actions.add_parser("capture", help="render a single part from above")
    snap.add_argument("model", type=Path)
    snap.add_argument("base", type=Path)
    snap.add_argument("output", type=Path)
    snap.add_argument("--solid")
    snap.add_argument("--size", type=int, default=400)
    fit = actions.add_parser("fit", help="inspect five images and refine a fitted shell")
    fit.add_argument("images", type=Path)
    fit.add_argument("base", type=Path)
    fit.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        if args.action == "capture":
            capture(args.model, args.base, args.output, args.solid, args.size)
            print("Saved five calibrated views")
        else:
            result = run(args.images, args.base, args.output)
            print(result["status"], "depth in mm", result.get("depth_mm", "undetermined"))
    except (ValueError, KeyError, OSError) as error:
        cli.error(str(error))
