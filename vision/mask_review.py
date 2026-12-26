"""Optional OpenCV review of aligned masks. No resizing or registration."""
import argparse
import json
from math import hypot
from pathlib import Path

import cv2
import numpy as np


def _validate(reference, prediction):
    if (reference.ndim != 2 or not reference.size or reference.shape != prediction.shape
            or reference.dtype != bool or prediction.dtype != bool):
        raise ValueError("expected equally sized H x W boolean masks with H, W >= 1")


def _boundary(mask):
    cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    core = cv2.erode(mask.astype(np.uint8), cross, borderType=cv2.BORDER_CONSTANT, borderValue=0)
    return mask & (core == 0)


def _distances(source, target):
    field = cv2.distanceTransform((~target).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    return field[source]


def measure(reference, prediction):
    """Compare two H x W bool masks at pixel centers.

    A contour pixel touches background on a side, including holes and the
    outside of the frame. Mean and p95 pool nearest-contour distances in both
    directions, weighting each contour pixel equally. Two empty masks score
    IoU 1 and zero distances. A single empty mask scores IoU 0 and uses the
    frame diagonal hypot(H, W) as a finite penalty for both distances.
    """
    _validate(reference, prediction)
    common = int(np.count_nonzero(reference & prediction))
    missing = int(np.count_nonzero(reference)) - common
    excess = int(np.count_nonzero(prediction)) - common
    union = common + missing + excess
    if reference.any() and prediction.any():
        a, b = _boundary(reference), _boundary(prediction)
        distances = np.concatenate((_distances(a, b), _distances(b, a)))
        mean = float(distances.mean(dtype=np.float64))
        p95 = float(np.percentile(distances, 95))
    else:
        mean = p95 = hypot(*reference.shape) if union else 0.0
    return dict(iou=common / union if union else 1.0, contour_mean_px=mean,
                contour_p95_px=p95, missing_pixels=missing, excess_pixels=excess)


def overlay(reference, prediction):
    """Return RGB uint8 with missing blue, excess red and overlap pale on navy."""
    _validate(reference, prediction)
    colors = np.array([[13, 24, 46], [255, 76, 64], [48, 146, 255], [221, 231, 238]], np.uint8)
    return colors[2 * reference.astype(np.uint8) + prediction]


def canny_links(rgb, mask):
    """Return float32 [0, 1] evidence for cuts between columns x and x+1.

    Inputs are V x H x W x 3 uint8 RGB and V x H x W bool. Use either
    Canny endpoint and the actual across-link contrast to locate a vertical
    ridge regardless of polarity. Exclude a pixel around the silhouette.
    """
    if (mask.ndim != 3 or min(mask.shape[1:]) < 1 or mask.dtype != bool
            or rgb.shape != (*mask.shape, 3) or rgb.dtype != np.uint8):
        raise ValueError("expected V x H x W x 3 uint8 RGB and V x H x W bool masks")
    views, height, width = mask.shape
    links = np.empty((views, height, width - 1), np.float32)
    for out, image, foreground in zip(links, rgb, mask):
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        edges = cv2.Canny(gray, 32, 64, L2gradient=True) != 0
        inside = cv2.erode(foreground.astype(np.uint8), None).astype(bool)
        valid = inside[:, :-1] & inside[:, 1:] & (edges[:, :-1] | edges[:, 1:])
        contrast = np.abs(np.diff(gray.astype(np.int16), axis=1))
        out[:] = valid * np.minimum(contrast / 64.0, 1.0)
    return links


def _read_alpha(path):
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 3 or image.shape[2] != 4:
        raise ValueError("expected an image with an alpha channel")
    return image[:, :, 3] > 0


def main(argv=None):
    cli = argparse.ArgumentParser(description="Compare two aligned cutouts using alpha > 0.")
    cli.add_argument("reference", type=Path)
    cli.add_argument("prediction", type=Path)
    cli.add_argument("output", type=Path, help="new directory for overlay.png and metrics.json")
    args = cli.parse_args(argv)
    try:
        ref, pred = _read_alpha(args.reference), _read_alpha(args.prediction)
        metrics = measure(ref, pred)
        bgr = cv2.cvtColor(overlay(ref, pred), cv2.COLOR_RGB2BGR)
        ok, png = cv2.imencode(".png", bgr)
        if not ok:
            cli.error("failed to encode overlay")
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "overlay.png").write_bytes(png.tobytes())
        (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError, cv2.error) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
