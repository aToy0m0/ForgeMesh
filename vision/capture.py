"""Capture color, foreground, region, geometric normals and depth from a static GLB."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import Scene
from surfaces import patches, visible


def camera(rng):
    azimuth, elevation = rng.uniform(-np.pi, np.pi), rng.uniform(.12, 1.46)
    c, s = np.cos(azimuth), np.sin(azimuth)
    h, v = np.sin(elevation), np.cos(elevation)
    eye = np.array([c*v, s*v, h])
    side = np.array([-s, c, 0.])
    tilt = rng.uniform(-np.pi, np.pi)
    up = np.cross(eye, side)*np.cos(tilt) + side*np.sin(tilt)
    return dict(eye=eye.tolist(), up=up.tolist(), margin=float(rng.uniform(.04,.16)),
                lighting=str(rng.choice(["softbox","strip"])), light_angle=float(rng.uniform(0,360)))


def shot(scene, groups, pose, side=88, rays=2):
    rgb, maps = scene.render(size=(side, side), rays=rays, capture=True,
                             bg="828282", threads=2, **pose)
    face, normal, depth = visible(maps, groups)
    return dict(rgb=np.array(rgb), faces=face,
                normals=np.rint(np.clip(normal,-1,1)*127).astype(np.int8),
                depth=depth.astype(np.float16))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--views", type=int, default=32)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--node", action="append")
    parser.add_argument("--smooth", action="store_true",
                        help="render RGB at 2x2 subpixels with 6 rays, keep pixel-center labels")
    args = parser.parse_args()
    if not 1 <= args.views <= 4096:
        parser.error("supply 1 to 4096 views")
    scene = Scene(args.model, include=args.node)
    rng = np.random.default_rng(args.seed)
    groups = patches(scene.triangles)
    data = []
    for _ in range(args.views):
        pose = camera(rng)
        frame = shot(scene, groups, pose)
        if args.smooth:
            frame["rgb"] = np.asarray(scene.render(**pose, aa=2, rays=6, bg="828282",
                                                   size=(88,88), threads=2))
        data.append(frame)
    parent = np.frombuffer(sha256(args.model.read_bytes()).digest(), dtype="uint8")
    with args.output.open("xb") as f:
        np.savez_compressed(f, parent=parent, **{k:np.stack([d[k] for d in data]) for k in data[0]})


if __name__ == "__main__":
    main()
