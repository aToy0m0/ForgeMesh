"""Fit one calibrated rotation series to a closed rectangular or chamfered loft."""
import argparse
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from parts import Assembly
from inspect_mesh import inspect

METHODS = ("orbit", "box", "fixed", "gradient", "canny", "learned", "combined")


def frames(folder, index=0, views=None):
    """Read calibrated cutouts. Color and alpha are the only image inputs."""
    meta = json.loads((folder/"cameras.json").read_text(encoding="utf8"))
    if meta["format"] != 1 or meta["elevation"] != 0 or not 0 <= index < len(meta["series"]):
        raise ValueError("select an existing series with a horizontal orbit")
    record = meta["series"][index]
    name = f"part-{index:03}" if index else "assembly"
    if record["folder"] != name:
        raise ValueError("unexpected series directory")
    n = len(meta["yaw"])
    k = n if views is None else views
    if not 4 <= k <= n <= 360 or n % k or k % 4:
        raise ValueError("use a multiple of four that divides the frame count")
    side = meta["size"]
    if not 16 <= side <= 2048 or side*side*k > 64_000_000:
        raise ValueError("unsupported image size")
    rgba = []
    for i in range(0, n, n//k):
        with Image.open(folder/name/f"{i:03}.png") as image:
            if image.mode != "RGBA" or image.size != (side, side):
                raise ValueError("expected aligned square RGBA cutouts")
            rgba.append(np.asarray(image))
    a = np.stack(rgba)
    angles = np.asarray(meta["yaw"][::n//k], dtype=float)
    if not np.allclose(angles, np.arange(k)*360/k, rtol=0, atol=1e-5):
        raise ValueError("expected uniformly spaced azimuths starting at zero")
    return a[:, :, :, :3], a[:, :, :, 3] > 0, angles, record["frame"]["scale"]


def evidence(rgb, mask, method, models=None):
    """Estimate cut strength between adjacent horizontal pixels, excluding the silhouette."""
    if method in ("box", "fixed", "orbit"):
        return None
    if method == "canny":
        from mask_review import canny_links
        return canny_links(rgb, mask)
    if method not in ("learned", "gradient", "combined"):
        raise ValueError("unsupported cue")
    if method in ("gradient", "combined"):
        delta = np.diff(rgb.astype(np.float32), axis=2)
        step = np.sqrt(np.mean(delta**2, axis=3))
        gradient = np.clip(step/64., 0, 1)
        if method == "gradient":
            return gradient * (mask[:, :, :-1] & mask[:, :, 1:])
    if not models:
        raise ValueError("a directional model is required")
    from panels import maps
    learned = maps(models, rgb, mask, multiview=True)[:, 1, :, :-1]
    score = learned if method == "learned" else (learned+gradient)*.5
    return score * (mask[:, :, :-1] & mask[:, :, 1:])


def load_models(directory, device):
    from infer import load_bundle
    models, card = load_bundle(directory, device)
    if "cut" not in card["regions"]:
        raise ValueError("use a calibrated directional model")
    return models


def loft(sections):
    """Use consistently aligned rings. Each straight side remains a single planar strip."""
    result = Assembly()
    result.material("shell", "DDDBD4", .35, .38)
    result.group("Shell")
    rings = []
    clipped = np.max(sections[:, 5]) > 0
    for z, x0, x1, y0, y1, cut in sections:
        if not 0 <= cut < .5*min(x1-x0, y1-y0):
            raise ValueError("invalid cross section")
        if clipped:
            # Keep distinct vertices at a clip ending in a sharp corner.
            c = max(cut, .0001)
            strip = [(x0+c,y0), (x1-c,y0), (x1,y0+c), (x1,y1-c),
                     (x1-c,y1), (x0+c,y1), (x0,y1-c), (x0,y0+c)]
        else:
            strip = [(x0,y0), (x1,y0), (x1,y1), (x0,y1)]
        rings.append([[x, y, z] for x, y in strip])
    result.skin("housing", "shell", rings, crease=1)
    return result


def reproject(model, masks, angles, scale, folder=None):
    """Compare the saved GLB to its inputs, using the same camera without alignment."""
    from turntable import Scene, camera
    scene = Scene(model)
    height, width = masks.shape[1:]
    scores = []
    if folder is not None:
        folder.mkdir()
    for i, (target, yaw) in enumerate(zip(masks, angles)):
        image, maps = scene.render(eye=camera(yaw, 0), center=[0, 0, 0], scale=scale,
                                   size=(width, height), capture=True, rays=0,
                                   lighting="softbox", light_angle=27)
        estimate = maps["triangle"] >= 0
        if estimate[[0, -1]].any() or estimate[:, [0, -1]].any():
            raise ValueError(f"Reconstruction touches the image border at {yaw:g} degrees")
        scores.append(float((target & estimate).sum() / (target | estimate).sum()))
        if folder is not None:
            image.putalpha(Image.fromarray(estimate.astype("u1") * 255))
            image.save(folder/f"{i:03}.png")
    return scores


def build(output, masks, angles, scale, method, scores=None, *, save_views=False):
    """Save a model centered on the camera origin, in a new local directory."""
    from shell_fit import fit_sections
    if output.exists():
        raise FileExistsError(output)
    if method not in METHODS:
        raise ValueError("unknown method")
    mode = method if method in ("box", "fixed", "orbit") else "edges"
    if (mode == "edges") != (scores is not None):
        raise ValueError("edge evidence does not match the selected method")
    sections = fit_sections(masks, angles, scale, mode=mode, evidence=scores)
    masks = np.asarray(masks, dtype=bool)
    if not masks.any(axis=(1, 2)).all():
        raise ValueError("Export requires a nonempty silhouette at every angle")
    if masks[:, [0, -1]].any() or masks[:, :, [0, -1]].any():
        raise ValueError("Input touches the frame. Recapture with a margin")
    shape = loft(sections)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        result = Path(temp)/"model"
        result.mkdir()
        (result/".gitignore").write_text("*\n", encoding="ascii")
        shape.export(result/"shell")
        glb = result/"shell.glb"
        audit = inspect(glb)["summary"]
        if audit["topology_issues"] or audit["solids"] != 1:
            raise ValueError("shell failed topology inspection")
        ious = reproject(glb, masks, angles, scale, result/"views" if save_views else None)
        worst = int(np.argmin(ious))
        if ious[worst] < .90:
            raise ValueError(f"Insufficient input overlap at {angles[worst]:g} degrees "
                             f"(IoU {ious[worst]:.3f} < 0.90). Check isolation and section shape")
        info = dict(input_iou=ious, jst=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
                    method=method, yaw=np.asarray(angles).tolist(), pixels_per_meter=scale,
                    masks=sha256(masks.tobytes()).hexdigest(),
                    evidence=sha256(scores.tobytes()).hexdigest() if scores is not None else None,
                    sections_cm=sections.tolist(), audit=audit, glb=sha256(glb.read_bytes()).hexdigest())
        (result/"fit.json").write_text(json.dumps(info, indent=2, allow_nan=False)+"\n", encoding="utf8")
        result.rename(output)
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--series", type=int, default=0, help="0 for assembly, otherwise part number")
    parser.add_argument("--views", type=int, help="uniform subset of the captured views")
    parser.add_argument("--method", choices=METHODS, default="orbit")
    parser.add_argument("--model", type=Path, help="trusted links model for learned or combined cues")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--save-views", action="store_true", help="keep the aligned RGBA re-renders")
    args = parser.parse_args()
    if (args.method in ("learned", "combined")) != bool(args.model):
        parser.error("supply a directional model only for learned or combined cues")
    rgb, mask, angles, scale = frames(args.capture, args.series, args.views)
    models = load_models(args.model, args.device) if args.model else None
    cues = evidence(rgb, mask, args.method, models)
    report = build(args.output, mask, angles, scale, args.method, cues, save_views=args.save_views)
    print(len(report["sections_cm"]), "sections, saved and checked shell.glb,",
          f"minimum input IoU {min(report['input_iou']):.3f}")
