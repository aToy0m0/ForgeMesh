"""Turn part depth and shared polygon corners into a draft or a closed ForgeMesh plate."""
import argparse
import base64
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from depth_planes import lift

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from parts import Assembly


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def preview_samples(profiles, owner):
    # Only the interactive copy is compacted. The point cloud and NPZ retain doubles.
    if profiles is None or owner.size > 1024**2:
        return None
    pixels = np.empty((*owner.shape, 5), dtype="<f4")
    pixels[..., :3] = profiles.xyz
    pixels[..., 3] = profiles.height
    pixels[..., 4] = owner
    return dict(width=owner.shape[1], height=owner.shape[0],
                samples=base64.b64encode(pixels).decode("ascii"))


def estimate(rgb, mask, runs):
    """Average geometry heads in the input frame, including a mirrored pass."""
    import torch
    from field import features, network

    if (not runs or rgb.dtype != np.uint8 or mask.dtype != bool or
            rgb.shape != (*mask.shape, 3) or mask.ndim != 2 or not mask.any() or
            min(mask.shape) < 4 or max(mask.shape) > 1024):
        raise ValueError("expected a masked RGB part crop with 4 to 1024 pixels per side")
    hashes, values = [], []
    with torch.inference_mode():
        x = torch.from_numpy(rgb.copy()).permute(2, 0, 1)[None].float() / 255
        v = features(x, torch.from_numpy(mask.copy())[None])
        pair = torch.cat([v, v.flip(-1)])
        for folder in runs:
            info = json.loads((folder / "run.json").read_text(encoding="utf8"))
            weight = folder / "weights.pt"
            if info["config"]["arm"] != "context-geometry":
                raise ValueError("a depth head trained with context-geometry is required")
            if digest(weight) != info["weights"] or info["weights"] in hashes:
                raise ValueError("changed or duplicate geometry checkpoint")
            hashes.append(info["weights"])
            model = network("context")
            model.load_state_dict(torch.load(weight, map_location="cpu", weights_only=True))
            pred = model.eval()(pair)[:, 4].sigmoid()
            values.extend([pred[0], pred[1].flip(-1)])
        samples = torch.stack(values)
        return (samples.mean(0).numpy() * mask, samples.std(0, unbiased=False).numpy() * mask, hashes)


def run(spec, source, out, *, runs=(), weights=None, draft=False, scan_radius=None):
    if out.exists():
        raise FileExistsError(out)
    params = json.loads(spec.read_text(encoding="utf8"))
    if not isinstance(params, dict) or not {"uv", "facets"} <= params.keys():
        raise ValueError("the drawing must contain uv and facets")
    if "weights" in params or "depth" in params:
        raise ValueError("use the source file and --weights for pixel data")
    span = params.pop("range_cm", None)
    backing = params.pop("back", None)
    if not draft and backing is None:
        raise ValueError("set back in cm or request a draft")
    hashes = dict(spec=digest(spec), source=digest(source))
    if runs:
        import torch
        from PIL import Image, ImageOps
        if span is None:
            raise ValueError("a predicted relative map requires range_cm")
        torch.set_num_threads(4)
        with Image.open(source) as im:
            if "A" not in im.getbands():
                raise ValueError("supply a crop with an alpha mask")
            rgba = np.array(ImageOps.exif_transpose(im).convert("RGBA"))
        mask = rgba[:, :, 3] > 0
        depth, spread, hashes["checkpoints"] = estimate(rgba[:, :, :3], mask, runs)
        reliability = mask / (1 + (spread / .03) ** 2)
    else:
        depth = np.load(source, allow_pickle=False)
        if not isinstance(depth, np.ndarray) or depth.dtype.kind not in "fui" or depth.ndim != 2:
            raise ValueError("expected one 2D numeric NPY file")
        reliability = np.ones(depth.shape)
    if span is not None:
        lo, hi = map(float, span)
        if not np.isfinite([lo, hi]).all() or lo >= hi:
            raise ValueError("range_cm must increase from far to near")
        depth = lo + (hi - lo) * depth.astype(float)
    if weights is not None:
        trust = np.load(weights, allow_pickle=False)
        if (not isinstance(trust, np.ndarray) or trust.dtype.kind not in "fuib" or
                trust.shape != depth.shape or not np.isfinite(trust).all() or (trust < 0).any()):
            raise ValueError("weights must be nonnegative and match the crop")
        hashes["weights"] = digest(weights)
        reliability *= trust
    surface = lift(depth, weights=reliability, **params)
    profiles = None
    if scan_radius is not None:
        from scanlines import scan
        camera = {k: params[k] for k in ("origin", "distance", "pixels_per_unit") if k in params}
        profiles = scan(depth, weights=reliability, radius=scan_radius, owner=surface.owner,
                        noise=params.get("huber", 1.), **camera)
        surface = lift(profiles.height, weights=profiles.weights, **params)
    active = surface.owner >= 0
    # Keep the interactive draft independent of the image files and output triangles.
    report = dict(jst=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
                  inputs=hashes, uv_px=np.asarray(params["uv"], dtype=float).tolist(),
                  vertices_cm=surface.vertices.tolist(), facets=surface.facets,
                  normals=surface.normals.tolist(), samples=surface.samples.tolist(),
                  rmse_cm=[None if np.isnan(x) else float(x) for x in surface.rmse],
                  free_parameters=surface.free_parameters, iterations=surface.iterations,
                  depth_samples=int(active.sum()), draft=draft)
    # A rejected backing must not leave an apparently complete run.
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temporary:
        folder = Path(temporary) / "result"
        folder.mkdir()
        if not draft:
            plate = Assembly()
            plate.material("coat", "7DADA7")
            plate.group("Part")
            plate.fold("Plate", "coat", surface.vertices, surface.facets, back=backing, crease=.25)
            plate.export(folder / "plate", measure_folds=True)
            report["glb"] = digest(folder / "plate.glb")
        np.save(folder / "owner.npy", surface.owner, allow_pickle=False)
        np.save(folder / "height.npy", depth, allow_pickle=False)
        if profiles is not None:
            profiles.save(folder / "sections.npz")
            profiles.write_points(folder / "points.ply")
            report["scan"] = dict(radius=scan_radius, points=int(profiles.valid.sum()),
                                  interior=int(profiles.interior.sum()),
                                  interior_used=int((profiles.interior & active).sum()),
                                  sections=digest(folder / "sections.npz"),
                                  ply=digest(folder / "points.ply"))
        if runs:
            np.save(folder / "spread.npy", spread, allow_pickle=False)
        (folder / "fit.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf8")
        html = (HERE / "depth/preview.html").read_text(encoding="utf8")
        html = html.replace("__SHEET__", json.dumps(report, allow_nan=False))
        html = html.replace("__PROFILES__", json.dumps(preview_samples(profiles, surface.owner)))
        (folder / "preview.html").write_text(html, encoding="utf8")
        folder.rename(out)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="polygon and camera JSON")
    parser.add_argument("source", type=Path, help="signed heights in NPY or a masked crop with --run")
    parser.add_argument("output", type=Path, help="new folder")
    parser.add_argument("--run", type=Path, action="append", default=[], help="geometry training folder")
    parser.add_argument("--weights", type=Path, help="optional per-pixel reliability NPY")
    parser.add_argument("--draft", action="store_true", help="inspect the recovered skin before export")
    parser.add_argument("--scan-radius", type=int, help="fit crossing profiles, 2 to 32 pixels per side")
    args = parser.parse_args()
    fit = run(args.spec, args.source, args.output, runs=args.run, weights=args.weights,
              draft=args.draft, scan_radius=args.scan_radius)
    print(len(fit["vertices_cm"]), "vertices,", len(fit["facets"]), "faces,", fit["depth_samples"], "samples")
