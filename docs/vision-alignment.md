**English** · [日本語](ja/vision-alignment.md)

# Fit one model to several silhouettes

A housing can match a front view and still be too shallow from the side. Start with an editable recipe. Fix each camera and mark which dimensions can move. The optional [Ceres Solver](https://ceres-solver.readthedocs.io/latest/nnls_modeling.html) extension adjusts one set of 3D controls across all views. Add a few corresponding landmarks to keep a hub or socket in position.

[Build the engine](../README.md#build-the-lamp) · [Capture a turntable](vision-turntable.md) · [All guides](index.md)

## Run a four-view check

Build the engine and install the base requirements first. Install [Ceres 2.2 with its dependencies](https://ceres-solver.readthedocs.io/latest/installation.html) for the same architecture and compiler. CMake needs its package configuration. If discovery fails, add `-DCeres_DIR="path/to/the/config/directory"` to the configure command, pointing to the directory containing `CeresConfig.cmake`. For shared dependencies, keep the required runtime libraries available to the loader. Use one OpenCV distribution in the environment.

```bat
python -m pip install scipy opencv-python-headless
cmake -S vision/ceres -B vision/ceres/build -DCMAKE_BUILD_TYPE=Release
cmake --build vision/ceres/build --config Release
python vision/test_reprojection.py
python vision/test_alignment.py
```

Both tests must run without skips to verify the extension. If the library is missing, the fit fails explicitly. Existing engine builds and orthographic renders can still run without Ceres.

Generate a small chamfered case, four reference masks from a larger target and one top landmark. Run from the repository root using new directories.

```bat
python vision/test_alignment.py --example case
python vision/align.py case/source.json case/blocks.json case/cameras.json case/masks.npz case/result --landmarks case/landmarks.json --iterations 15 --prior-px 8 --angle-px 4 --tangent-weight 0.7
```

Open `case/result/before-01.png` and `after-01.png` for the side view. Compare the corresponding `-delta.png` images. **Blue** shows missing area, **red** shows excess, pale pixels overlap. In the included test each final IoU must exceed 0.96. This checks a simple, known shape and calibrated synthetic views. It does not predict accuracy on artwork.

Run a second fit without `--landmarks case/landmarks.json` and choose a different output directory to isolate the effect of the mark. Keep every other argument fixed.

## Supply your own views

| Input | Contract |
|---|---|
| `source.json` | Native recipe with uniquely named solids, groups and world coordinates in centimeters. Use section rings or folded point meshes. |
| `blocks.json` | One list of linked movements. Unbound solids stay fixed. Bind each part or group pivot at most once. |
| `cameras.json` | A mapping of 2–16 view names to fixed cameras. Insertion order determines image numbering. |
| `masks.npz` | One H × W array per camera under the exact same name. Use bool or 0/1 uint8 and 16–4096 pixels per side. Leave an empty border and remove text and cast shadows. |
| `landmarks.json` | Optional mapping from view names to lists of matching 3D and 2D points. Omit unknown or hidden landmarks. |

### Cameras

```json
{
  "side": {"eye": [0, 1, 0], "up": [0, 0, 1], "center": [0, 0, 0], "scale": 120, "distance": 6},
  "top": {"eye": [0, 0, 1], "up": [1, 0, 0], "center": [0, 0, 0], "scale": 120}
}
```

The frame is Z-up. `eye` points from the center toward the viewer. `up` determines image orientation. The center is in meters, scale is pixels per meter on the center plane. Omit distance for orthographic projection. A positive distance in meters places a pinhole along the normalized eye direction. Check the original render against your image before adjusting geometry. Camera errors can produce misleading changes in thickness.

### Controls

```json
[{
  "parts": ["Case_Cover"],
  "pivots": ["Case"],
  "effects": {
    "width": [[0, 0, 0, 0], [0, 0.3, 0, 0], [0, 0, 0, 0]]
  }
}]
```

For each point, multiply the matrix by `[x, y, z, 1]` in centimeters. Scale the resulting displacement by the control value and add it to the original point. Here a value of 1 expands the Y dimension by 30% about zero. The last column translates the point. Use the same control name across blocks to link their motion. Include moving group pivots explicitly. Fold backing vectors receive only the linear change. Each block preserves coplanarity and the authored face boundaries. A shear can distort a circular bearing, so choose the permitted movements and inspect the result.

### Landmarks

```json
{
  "top": [
    {"part": "Case_Cover", "cm": [60, 0, 0], "pixel": [128, 29.2], "weight": 20}
  ]
}
```

Pixel coordinates start at the top left with the first pixel center at (0.5, 0.5). Provide a rest point on the named bound part. Its 3D position follows that part. Weight multiplies the robust cost of a point and defaults to 1. The solver does not decide whether a correspondence is valid.

## Read the result

The renderer identifies visible contour points by triangle ID and depth. OpenCV finds boundaries, then a nearest-neighbor search pairs samples in both directions. The C++ extension minimizes robust reprojection errors with a Huber loss and a quadratic penalty for motion from the rest shape. It uses up to 96 shared controls in [−1, 1]. Correspondences refresh after each solve.

- Increase `--prior-px` to resist deformation. Set `--huber-px` to the residual size where large misses start losing influence.
- `--angle-px` includes contour orientation when pairing samples. A lower positive `--tangent-weight` allows points to slide along an edge.
- `--samples` controls the budget per direction per image. The combined limit is 32,768 observations including landmarks. Increasing samples changes the relative influence of landmarks and the prior.

Eligible iterations preserve or improve IoU for every input view and mean input landmark error relative to the start. The tool checks candidates in descending order of mean silhouette intersection over union (IoU). Step zero means the original was retained. The result folder contains editable JSON and GLB pairs, renders, difference maps and `fit.json` with JST timestamps, hashes, camera order, controls, step history and checks. Existing output directories are refused.

Both exports are reloaded. A topology fault in the fitted model, a split connected component, new containment, a crossing between previously separated solids or a regressed exported view rejects that iteration. The tool records the reason in `fit.rejected`, prints it and tries the next ranked candidate. An invalid source or a failed export aborts the run. The contact tolerance is 1 mm. Review `new_crossings_within_tolerance` for touching pairs whose classification changed. These checks do not certify mechanical clearance or motion.

IoU scores projected area. The contour distance pools nearest boundary distances in both directions, in pixels. Neither measures material, hidden geometry or assembly quality. Keep a separate angle or landmarks out of the fit if you need an independent check.
