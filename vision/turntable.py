"""Capture a synchronized orthographic turntable, including optional isolated components."""
import argparse
from copy import copy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare import world
from mesh import load
from studio import Scene


def catalog(source):
    """Preserve the exact triangle order consumed by Scene and its texture mappings."""
    nodes, solids = {}, {}
    cursor = 0
    for i, _, indices, prim, _ in world(*source, attributes=True):
        name = source[0]["nodes"][i].get("name", str(i))
        n = indices.size // 3
        nodes.setdefault(name, []).append((cursor, cursor + n))
        start = 0
        for label, first, count in prim.get("extras", {}).get("solids", []):
            if (not isinstance(label, str) or not label or type(first) is not int
                    or type(count) is not int or first != start or count < 1 or first + count > n):
                raise ValueError("invalid solid range")
            if label in solids:
                raise ValueError("ambiguous solid name")
            solids[label] = [(cursor + start, cursor + start + count)]
            start += count
        if start and start != n:
            raise ValueError("incomplete solid ranges")
        cursor += n
    return nodes, solids, cursor


def isolate(scene, ranges):
    """Share the texture atlas. Copy only the triangle records in this selection."""
    keep = np.zeros(len(scene.triangles), dtype=bool)
    for a, b in ranges:
        keep[a:b] = True
    if not keep.any():
        raise ValueError("empty selection")
    part = copy(scene)
    part.triangles = scene.triangles[keep]
    part.materials = scene.materials[keep]
    part.points = part.triangles[:, :, :3].reshape(-1, 3)
    if scene.surface_args:
        mapping, atlas, side, count = scene.surface_args
        part.surface_args = (mapping[keep], atlas, side, count)
    return part, keep


def frame(scene, side, elevation):
    """Fit a fixed Z-axis cylinder to keep center and scale constant during rotation."""
    p = scene.points.astype(float)
    center = (p.max(0) + p.min(0)) * .5
    q = p - center
    radius = np.linalg.norm(q[:, :2], axis=1)
    tilt = np.deg2rad(abs(elevation))
    height = np.abs(q[:, 2]) * np.cos(tilt) + radius * np.sin(tilt)
    span = 2 * max(radius.max(), height.max())
    if not np.isfinite(span) or span <= 0:
        raise ValueError("empty camera span")
    return dict(center=center.tolist(), scale=.92 * side / span)


def camera(yaw, elevation):
    a, e = np.deg2rad([yaw, elevation])
    return [np.sin(a)*np.cos(e), -np.cos(a)*np.cos(e), np.sin(e)]


def render(scene, camera_frame, eye, side, rays, smooth):
    opts = dict(**camera_frame, eye=eye, size=(side, side), bg="828282",
                lighting="softbox", light_angle=27)
    rgb, aux = scene.render(**opts, capture=True, rays=0 if smooth else rays)
    if smooth:
        rgb = scene.render(**opts, rays=rays, aa=2)
    return np.asarray(rgb), aux


def capture_series(scene, folder, record, spec, parent, full=None, keep=None):
    if spec["targets"]:
        from surfaces import patches, visible
    folder.mkdir()
    frame_info = record["frame"]
    labels = patches(scene.triangles) if spec["targets"] else None
    images, masks, rows = [], [], []
    side = spec["size"]
    for i, eye in enumerate(spec["eyes"]):
        rgb, maps = render(scene, frame_info, eye, side, spec["rays"], spec["smooth"])
        ids = maps["triangle"]
        fg = ids >= 0
        if not fg.any():
            raise ValueError(f"empty isolated view {i} in {record['folder']}")
        rgba = np.dstack((rgb, fg.astype("u1")*255))
        Image.fromarray(rgba).save(folder/f"{i:03}.png")
        if labels is not None:
            face, normal, depth = visible(maps, labels)
            rows.append(dict(rgb=rgb, faces=face,
                             normals=np.rint(127*np.clip(normal, -1, 1)).astype("i1"),
                             depth=depth.astype("f2")))
        if full is None:
            images.append(ids)
        else:
            # These supports have exactly the same framing as the assembly.
            ids = full[i]
            assembled = (ids >= 0) & keep[ids]
            _, wide = render(scene, spec["series"][0]["frame"], eye, side, 0, False)
            alone = wide["triangle"] >= 0
            masks.append((assembled, alone))
    if rows:
        with (folder/"views.npz").open("xb") as stream:
            np.savez_compressed(stream, parent=parent,
                                **{k:np.stack([row[k] for row in rows]) for k in rows[0]})
    if masks:
        visible_mask, isolated = np.stack(masks).transpose(1, 0, 2, 3)
        np.savez_compressed(folder/"support.npz", visible=visible_mask, isolated=isolated)
        record["visible_pixels"] = visible_mask.sum((1, 2)).tolist()
        record["isolated_pixels"] = isolated.sum((1, 2)).tolist()
    return images


def generate(model, output, *, views=24, size=256, elevation=0., nodes=(), solids=(),
             rays=4, smooth=False, targets=False):
    if (not 4 <= views <= 360 or not 16 <= size <= 2048 or not -89 <= elevation <= 89
            or not 0 <= rays <= 64 or (targets and size != 88)):
        raise ValueError("check view count, size, elevation and ray budget. Training needs size 88")
    if views*size*size > 64_000_000:
        raise ValueError("reduce the view count or resolution")
    if output.exists():
        raise FileExistsError(output)
    source = load(model)
    groups, parts, count = catalog(source)
    selected = []
    for kind, names, available in (("node", nodes, groups), ("solid", solids, parts)):
        if len(names) != len(set(names)) or any(n not in available for n in names):
            raise ValueError(f"unknown or duplicate {kind}. Check --list")
        selected.extend((kind, k, available[k]) for k in names)
    scene = Scene(source)
    if len(scene.triangles) != count:
        raise ValueError("different triangle order or count")
    parent = np.frombuffer(sha256(model.read_bytes()).digest(), dtype="u1")
    angles = [360*i/views for i in range(views)]
    spec = dict(format=1, jst=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
                parent=parent.tobytes().hex(), size=size, elevation=elevation,
                yaw=angles, eyes=[camera(a, elevation) for a in angles],
                rays=rays, smooth=smooth, targets=targets,
                series=[dict(kind="assembly", folder="assembly", name="Assembly",
                             frame=frame(scene, size, elevation))])
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        dest = Path(temp)/"frames"
        dest.mkdir()
        (dest/".gitignore").write_text("*\n", encoding="ascii")
        full = capture_series(scene, dest/"assembly", spec["series"][0], spec, parent)
        for i, (kind, name, ranges) in enumerate(selected, 1):
            obj, keep = isolate(scene, ranges)
            rec = dict(kind=kind, folder=f"part-{i:03}", name=name,
                       frame=frame(obj, size, elevation))
            capture_series(obj, dest/rec["folder"], rec, spec, parent, full, keep)
            spec["series"].append(rec)
        manifest = json.dumps(spec, ensure_ascii=True, allow_nan=False, indent=2)
        (dest/"cameras.json").write_text(manifest+"\n", encoding="utf8")
        template = Path(__file__).with_name("turntable.html").read_text(encoding="utf8")
        page = template.replace("__MANIFEST__", manifest.replace("<", "\\u003c"))
        (dest/"index.html").write_text(page, encoding="utf8")
        dest.rename(output)
    return spec


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("model", type=Path)
    cli.add_argument("output", nargs="?", type=Path)
    cli.add_argument("--list", action="store_true", help="list node and solid names, no rendering")
    cli.add_argument("--node", action="append", default=[])
    cli.add_argument("--solid", action="append", default=[])
    cli.add_argument("--views", type=int, default=24)
    cli.add_argument("--size", type=int, default=256)
    cli.add_argument("--elevation", type=float, default=0)
    cli.add_argument("--rays", type=int, default=4)
    cli.add_argument("--smooth", action="store_true", help="supersample RGB, keep center-sampled masks")
    cli.add_argument("--targets", action="store_true", help="also save training archives at size 88")
    opts = vars(cli.parse_args())
    if opts.pop("list"):
        nodes, solids, _ = catalog(load(opts["model"]))
        print(json.dumps(dict(nodes=sorted(nodes), solids=sorted(solids)), ensure_ascii=False, indent=2))
    elif opts["output"] is None:
        cli.error("supply a new output directory or use --list")
    else:
        opts["nodes"], opts["solids"] = opts.pop("node"), opts.pop("solid")
        result = generate(**opts)
        print(len(result["series"]), "series of", len(result["yaw"]), "frames")
