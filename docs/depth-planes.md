**English** · [日本語](ja/depth-planes.md)

# Build a folded plate from depth

Start with one visible part. Mark its outer contour and the lines where it folds. A paint edge stays on the same face. The optional C++ extension estimates plane slopes and corner positions from depth samples inside each polygon. It needs no candidate mesh.

[All guides](index.md) · [Folded plates](parts.md) · [Train a geometry model](vision-study.md)

## Build and verify

Use NumPy, a C++17 compiler, CMake 3.16 or newer and an Eigen 3.4 installation with its CMake configuration. The draft works independently of the exporter. For the complete test and solid export, [build ForgeMesh](../README.md#build-the-lamp) first. Use one architecture for Python, the compiler and the shared library. Set `Eigen3_DIR` at configure time if CMake cannot locate `Eigen3Config.cmake`.

```sh
cmake -S vision/depth -B vision/depth/build -DCMAKE_BUILD_TYPE=Release
cmake --build vision/depth/build --config Release
python vision/test_depth_planes.py
python vision/test_scanlines.py
```

Check that the native tests ran. An absent library skips the native suite and an absent PyTorch installation skips the checkpoint test. The plate tool reports a missing library directly.

## Try three connected faces

Run this Python example in a scratch directory. It creates a sloping roof with a broad central face. Keep the two generated inputs in the working directory for the commands that follow, or adjust their paths.

```python
import json
from pathlib import Path
import numpy as np

v, u = np.mgrid[:40, :64] + 0.5
rise = np.minimum(np.minimum(u, 64 - u), 20)
np.save("height.npy", 2 + 0.25 * rise + 0.05 * v)
spec = {
    "uv": [[0, 0], [20, 0], [44, 0], [64, 0],
           [0, 40], [20, 40], [44, 40], [64, 40]],
    "facets": [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6]],
    "pixels_per_unit": 4,
    "back": [0, 0, -0.3]
}
Path("drawing.json").write_text(json.dumps(spec), encoding="utf8")
```

From the repository root, write to new output folders.

```sh
python vision/lift.py drawing.json height.npy inspection --draft
python vision/lift.py drawing.json height.npy finished
```

Open `inspection/preview.html` locally. Drag the sheet, choose a face and inspect its corner IDs, normal, sample count and residual. The three quads share eight vertices. The central face spans vertices 1, 2, 6 and 5. Its heights are 7, 7, 9 and 9 cm. Its tilt is about 11.31°. The draft shows all faces through the sheet.

`finished/plate.json` keeps those polygons and adds the backing. `finished/plate.glb` contains triangles for rendering. Reopen the GLB to check the rim, mounting surface and moving neighbors. The reference only measures the visible side.

## Inspect the inside of the contour

Run the example again with a profile on every row and column. The radius sets the maximum number of neighbors on **each side**, from 2 to 32 pixels. Remove `--draft` and choose another output folder to export the plate.

```sh
python vision/lift.py drawing.json height.npy sections --scan-radius 4 --draft
```

Open `sections/preview.html`. Pick a point on either graph or move a slider. The same sample lights up on the rotating sheet. The example contains 2,560 observations, 2,356 inside the rim and 2,204 interior observations used by the planes. Moving the column across either shoulder changes the selected face. Each pixel contributes at most one observation, even at the intersection of two profiles.

1. Set zero weight on background and occluded pixels. Each gap ends a run. A sample with valid neighbors on all four sides counts as interior.
2. At each sample the native extension fits one line on each side of the center, excluding the center. It reports the angle between tangents and the difference in predicted height at the center. These diagnostics can cross a fold. Each side needs at least two samples.
3. The first fit identifies the polygon that owns each pixel. To refine height, the lines stop at that polygon's boundary or margin. The two directions contribute according to their residuals and the agreement of their predictions. The original observation remains in the estimate. A jump larger than the noise allowance suppresses the contribution of that direction. The second plane fit uses these heights and weights. It keeps the original polygon loops.

| Local output | Contents |
|---|---|
| `points.ply` | Original XYZ observations in cm, row order, without masked pixels. |
| `sections.npz` | `xyz_cm`, `filtered_cm`, `weights`, `bend_deg`, `step_cm`, `rim`, `rows`, `columns`. In the last dimension of a bend or step array, index 0 follows the row and index 1 follows the column. Positive bend indicates a crest, negative a valley. A positive step rises toward the camera going right or down. Missing estimates are NaN. |
| `owner.npy` | Zero-based face ID or −1 for an unused point. Compare it with `rim` to tell which interior points influenced the fit. |

Rows and columns store `[line, first, end)` in zero-based pixel indices. Rim bits 1 and 2 mark row starts and ends, 4 and 8 column starts and ends. Check validity before interpreting a zero rim. A masked pixel has no XYZ. The browser embeds 32-bit samples for up to 1,048,576 pixels. Larger inputs retain the counts, full-precision files and surface preview.

To test sensitivity, keep the same contour, anchors and calibration and replace only interior heights with their weighted mean. Compare the recovered corners and normals. For accuracy, measure separately against landmarks or views excluded from fitting. These sections describe visible surfaces. They cannot reveal hidden structure or determine material thickness.

## Use a part crop

| Input | Interpretation |
|---|---|
| `source` | A numeric 2D NPY array of heights in cm, increasing toward the viewer. Each sample sits at the pixel center. |
| `uv` and `facets` | Pixel corners from the upper left, right and down. Reuse a single zero-based ID at each shared corner. Use consistent winding and one connected disk without holes. |
| `pixels_per_unit`, `origin` | Pixels per cm, scalar or a horizontal and vertical pair. The origin defaults to the image center. Output coordinates point right, up and toward the camera. |
| `distance` | Omit for orthographic views. For perspective, give the distance from the camera to the image reference plane in cm. |
| `range_cm` | For a normalized map, supply the heights at values 0 and 1 in increasing order. Establish these from measured anchors or another view. |
| `--weights` | Optional matching 2D NPY array. Set weight zero on hidden pixels, uncertain borders or missing values. Otherwise use finite positive reliability weights. |
| `margin`, `huber` | Exclude samples up to this distance from polygon edges in pixels. Limit the influence of large errors in the fitted coordinate. Defaults are 0.5 and 1. |
| `ties`, `pins` | Equal-height ID pairs, and triples of vertex ID, height in cm and weight. A pin with weight zero fixes that height exactly. Positive weights add soft observations. |
| `back` | A common backing vector in cm for solid export. Choose it to keep every facet facing the same way in projection along the vector. |

To estimate the map from an RGBA crop, set `range_cm` and supply a trusted `context-geometry` run containing `run.json` and `weights.pt`. Install PyTorch and Pillow. The tool reads the crop at its original resolution after EXIF orientation. Alpha above zero includes a pixel. Use a crop near the training scale, from 4 to 1024 pixels per side. Repeat `--run` for different seeds. Each run contributes a direct and a mirrored prediction from the depth channel. The fit downweights pixel disagreement using `1 / (1 + (spread / 0.03)^2)`. This weight is a heuristic. A depth predictor can agree with itself and still miss a fold.

```sh
python vision/lift.py drawing.json crop.png observed --run geometry-run --draft
```

The corner coordinates must describe that exact crop. A boundary-only checkpoint cannot provide the required depth. A single relative map leaves metric scale, hidden geometry and the distinction between a seam and a fold unresolved.

## How the fit works

For an orthographic image, the unknown height on a face is `z = a x + b y + c`. For a pinhole at distance `d`, the affine coordinate over the projected image is `q = z / (1 - z/d)`. Divide `(x, y, q)` by `1 + q/d` to recover the 3D point. Perspective Huber thresholds and soft pin residuals use q. Reported depth RMSE always uses cm.

The solver imposes exact equality of incident planes on each shared ray. It minimizes weighted errors in the remaining degrees of freedom with iteratively reweighted Huber loss. A missing face may be recovered through shared corners and constraints. Its error is recorded as null. An underdetermined system, contradictory pins or a fully prescribed shape stops the operation.

Keep `fit.json` with its JST timestamp and input digests. `height.npy` stores the supplied or estimated height field, `owner.npy` records which face used each pixel and `spread.npy` records model disagreement when available. A value of -1 in the ownership map means unused. These files and the preview contain design information. Keep them local unless cleared for sharing.
