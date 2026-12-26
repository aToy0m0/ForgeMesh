"""Fit a short loft of rectangular sections with four equal 45-degree clips."""

import numpy as np


def _profiles(left, right, width, direction, orbit):
    """Solve centers and half widths for rows sharing the same visible views."""
    support = np.abs(direction)
    if orbit:
        support = np.column_stack((support, -support.min(axis=1)))
    profiles = np.full((left.shape[1], 5), np.nan)
    visible = (left < right).T
    for views in np.unique(visible, axis=0):
        if views.sum() < support.shape[1]:
            continue
        rows = (visible == views).all(axis=1)
        lo, hi = left[views][:, rows], right[views][:, rows]
        spans, _, rank, _ = np.linalg.lstsq(support[views], (hi - lo) / 2, rcond=1e-8)
        if rank < support.shape[1]:
            continue
        center = np.linalg.lstsq(direction[views], (hi + lo - width) / 2, rcond=None)[0]
        profiles[rows, :4:2] = (center - spans[:2]).T
        profiles[rows, 1:4:2] = (center + spans[:2]).T
        profiles[rows, 4] = spans[2] if orbit else 0
    # A one-pixel line does not resolve a pair of distinct faces.
    rows = np.flatnonzero(((profiles[:, 1:4:2] - profiles[:, :4:2]) >= 1.5).all(axis=1))
    if len(rows) < 2 or np.diff(rows).max() > max(3, 0.1 * np.ptp(rows)):
        raise ValueError("Insufficient common height or unresolved section widths")
    return rows, profiles[rows]


def _edge_clips(links, left, right, direction, radius):
    """Pool inward distances on both sides of each view and track a ridge in Z."""
    # Link i lies at pixel boundary i + 1. Exclude the silhouette itself.
    dist = np.arange(1, int(np.ceil(radius.max())) + 1)
    lo, hi = left[..., None], right[..., None]
    # Ignore a uniform predictor bias. On a three-pixel span both interior
    # links can be real cuts, so include the background for that baseline.
    boundary = np.arange(1, links.shape[2] + 1)
    interior = ((lo < boundary) & (boundary < hi)) | (hi - lo < 4)
    floor = np.min(links, axis=2, where=interior, initial=1, keepdims=True)
    allowed = dist < radius[:, None] - 1e-8
    score = np.zeros((*left.shape, dist.size))
    for index in (lo + dist - 1, hi - dist - 1):
        sample = np.take_along_axis(links, index.clip(0, links.shape[2] - 1), axis=2)
        score += np.where((2 * dist < hi - lo) & allowed, sample - floor, 0)
    # Nearby samples may straddle a pixel boundary. Prefer responses supported
    # by both the X and Y projections over a strong line in just one of them.
    smooth = np.pad(score, ((0, 0), (0, 0), (1, 1)))
    smooth = 2 * score + smooth[..., :-2] + smooth[..., 2:]
    axis = np.abs(direction[:, 0]) > 0.5
    x, y = smooth[axis].sum(axis=0), smooth[~axis].sum(axis=0)
    peaks = (x + y) / 4 + np.minimum(x, y)
    peaks[~allowed] = 0
    strength = peaks.max(axis=1)
    if np.count_nonzero(strength) < 2:
        raise ValueError("No repeated interior edge evidence")

    # A bounded transition cost lets a real fold change clip width abruptly.
    typical = np.median(strength[strength > 0])
    penalty = typical * np.minimum(0.35 * np.abs(dist[:, None] - dist), 1.5)
    path = np.empty_like(peaks, dtype=int)
    value = np.zeros(dist.size)
    for row, response in enumerate(peaks):
        previous = value - penalty
        path[row] = previous.argmax(axis=1)
        value = previous.max(axis=1) + response
    column = value.argmax()
    ridge = np.empty(len(peaks), dtype=int)
    for row in reversed(range(len(peaks))):
        ridge[row] = column
        column = path[row, column]

    # Refine the ridge to subpixel precision using the original link weights.
    weights = score.sum(axis=0) * (np.abs(dist - dist[ridge, None]) <= 1)
    total = weights.sum(axis=1)
    observed = np.flatnonzero(total > 0)
    if len(observed) < 2 or np.diff(observed).min() > 2:
        raise ValueError("No coherent interior edge run")
    # Include leading and trailing runs. Two adjacent detections must not
    # define a corner through a tall region with no supporting pixels.
    missing = np.diff(np.r_[-1, observed, len(peaks)]) - 1
    if missing.max() > max(3, 0.1 * len(peaks)):
        raise ValueError("Insufficient edge coverage across height")
    return np.interp(np.arange(len(peaks)), observed, weights[observed] @ dist / total[observed])


def _stations(z, profile):
    """Fit all five measurements together, with at most eight shared stations."""
    ends = np.array([z[0] - 0.5, z[-1] + 0.5])
    candidates = (z[1:] + z[:-1]) / 2
    hinges = np.maximum(z[:, None] - candidates, 0)
    base = np.column_stack((np.ones_like(z), z))

    def split(knots):
        # Project out the current spline. The squared projection on each
        # remaining hinge gives the exact reduction in least-squares error.
        q, _ = np.linalg.qr(np.column_stack((base, hinges[:, knots])))
        residual = profile - q @ (q.T @ profile)
        filtered = np.pad(residual, ((1, 1), (0, 0)), mode="edge")
        filtered = (filtered[:-2] + 2 * residual + filtered[2:]) / 4
        norm = (hinges**2).sum(axis=0) - ((q.T @ hinges) ** 2).sum(axis=0)
        gain = ((hinges.T @ residual) ** 2).sum(axis=1) / np.maximum(norm, 1e-10)
        for station in np.r_[ends, candidates[knots]]:
            gain[np.abs(candidates - station) < 2] = 0
        if gain.max() <= 1e-8:
            return None, False
        return gain.argmax(), np.abs(filtered).max() > 1

    knots = []
    while len(knots) < 6:
        candidate, needed = split(knots)
        if not needed:
            break
        knots.append(candidate)
        # Revisit early choices once neighboring folds have been introduced.
        for i in range(len(knots) - 1):
            replacement, _ = split(knots[:i] + knots[i + 1:])
            if replacement is not None:
                knots[i] = replacement
    stations = np.sort(np.r_[ends, candidates[knots]])
    basis = np.eye(len(stations))
    design = np.column_stack([np.interp(z, stations, values) for values in basis])
    fitted = np.linalg.lstsq(design, profile, rcond=None)[0]
    return np.column_stack((stations, fitted))


def fit_sections(masks, yaw, scale, mode="orbit", evidence=None):
    """Return increasing [z, xmin, xmax, ymin, ymax, corner] rows in cm.

    Masks are centered binary images (views, height, width), with +Z up.
    Yaw in degrees starts at -Y looking toward +Y, with +X to the right.
    Scale is pixels per meter. Use 8, 12 or 24 uniform views for orbit,
    or four signed axial views for box, fixed and edges. Edges requires
    horizontal cut confidences between successive pixels (width minus one).
    """
    masks, yaw, scale = np.asarray(masks), np.asarray(yaw), np.asarray(scale)
    if not isinstance(mode, str) or mode not in ("orbit", "box", "fixed", "edges"):
        raise ValueError("Unknown section fit mode")
    if masks.ndim != 3 or min(masks.shape) < 2 or masks.dtype.kind not in "bui":
        raise ValueError("Expected binary masks of shape (views, height, width)")
    if masks.dtype.kind != "b" and not ((masks == 0) | (masks == 1)).all():
        raise ValueError("Masks must be binary")
    count, height, width = masks.shape
    if scale.ndim or scale.dtype.kind not in "fiu" or not np.isfinite(scale) or scale <= 0:
        raise ValueError("Scale must be positive finite pixels per meter")
    if yaw.shape != (count,) or yaw.dtype.kind not in "fiu" or not np.isfinite(yaw).all():
        raise ValueError("Expected one finite yaw per mask")
    orbit = mode == "orbit"
    angles = np.sort(yaw.astype(float) % 360)
    if orbit:
        if count not in (8, 12, 24) or not np.allclose(np.diff(angles), 360 / count):
            raise ValueError("Orbit requires 8, 12 or 24 uniformly spaced views")
    elif count != 4 or not np.allclose(angles, [0, 90, 180, 270]):
        raise ValueError("Four signed axial views required")
    valid = masks.any(axis=2)
    if not orbit and not valid.any(axis=1).all():
        raise ValueError("Empty axial mask")
    radians = np.deg2rad(yaw.astype(float) % 360)
    direction = np.column_stack((np.cos(radians), np.sin(radians)))
    left = np.where(valid, masks.argmax(axis=2), width)
    right = np.where(valid, width - masks[..., ::-1].argmax(axis=2), 0)
    rows, profiles = _profiles(left, right, width, direction, orbit)
    if mode == "edges":
        links = np.asarray(evidence)
        if links.shape != (count, height, width - 1) or links.dtype.kind != "f":
            raise ValueError("Expected floating cut confidences of shape (views, height, width - 1)")
        if not np.isfinite(links).all() or links.min() < 0 or links.max() > 1:
            raise ValueError("Cut confidences must be finite and between zero and one")
        radius = (profiles[:, 1:4:2] - profiles[:, :4:2]).min(axis=1) / 2
        profiles[:, 4] = _edge_clips(links[:, rows], left[:, rows], right[:, rows], direction, radius)
    sections = _stations(height / 2 - rows[::-1] - 0.5, profiles[::-1])
    span = (sections[:, 2:5:2] - sections[:, 1:5:2]).min(axis=1)
    if np.any(span <= 0):
        raise ValueError("Nonpositive section width after fitting")
    sections[:, 5] = 0.12 * span if mode == "fixed" else sections[:, 5].clip(0, 0.49 * span)
    return sections * (100 / float(scale))
