**English** · [日本語](ja/vision-turntable.md)

# Rebuild a housing from a turntable

A part can disappear behind a neighboring panel. Capture the assembly and the isolated part at matching angles, then compare the visible pixel counts at one fixed scale. Use a separate close-up series for reconstruction.

The fitter assumes a single housing with horizontal rectangular sections. Each section can have four identical 45° corner cuts. Width, depth, center and cut size can change along the height. Use this for a first editable shell. Recesses, through-holes, rotated section axes, arbitrary curves and hidden attachments require a different construction. A single illustration does not supply calibrated camera poses or reliable views of the reverse side.

[Fit an existing assembly](vision-alignment.md)　·　[Capture format](vision.md)　·　[Train a boundary model](vision-study.md)　·　[Inspect a mesh](../README.md)　·　[All guides](index.md)

## 1 · Capture a reproducible example

Follow the [build instructions](../README.md) and install the base requirements. Run from the repository root. For a small test, save this example as `make_case.py`. Use a clean working directory for generated files. The example uses centimeters.

```python
from pathlib import Path
from parts import Assembly

if any(Path("case" + ext).exists() for ext in (".glb", ".json")):
    raise FileExistsError("Choose a new example name")

body = Assembly()
body.material("shell", "DECBB3")
body.group("enclosure")
body.block("housing", "shell", [0, -2, 0], [8, 3, 5], corner=.5)
body.group("rear")
body.block("key", "shell", [0, 3, 0], [3, 1, 3])
body.export("case")
```

```console
python make_case.py
python vision/turntable.py case.glb --list
python vision/turntable.py case.glb orbit --solid enclosure_housing --solid rear_key --views 24 --size 256 --smooth
```

Open `orbit/index.html` locally. Choose the rear key, drag the assembly or use the arrow keys. At 0° the housing hides the key. At 180° the key faces the camera. Displayed part images are enlarged. Visibility uses the two masks at the assembly's center and scale. A dash means that even the isolated part covers no pixels at that scale.

| File | Contents |
|---|---|
| `cameras.json` | Ordered series, azimuths, camera directions, centers in meters, pixels per meter, source digest and JST time |
| `assembly/000.png` | First RGBA view. Zero yaw looks from −Y. Positive yaw turns toward +X. Z points up. |
| `part-001/000.png` | First isolated selection at a fixed scale for its entire orbit. Foreground has positive alpha. |
| `part-001/support.npz` | Boolean arrays `visible` and `isolated` at assembly scale, indexed by view, row and column |

Use `--node` to capture a named group. All node selections precede the solid selections. `--smooth` supersamples color and retains one mask sample per pixel. `--targets --size 88` also creates training archives. Keep every view and selection from one design on the same side of a data split. Actual part labels, camera positions and generated images stay in the output directory. Treat it as private.

## 2 · Fit and verify

```console
python vision/shell.py orbit fitted --series 1 --views 24 --save-views
python vision/shell.py orbit eight --series 1 --views 8
python vision/shell.py orbit baseline --series 1 --views 4 --method box
python vision/shell.py orbit shading --series 1 --views 4 --method gradient
```

Series 0 is the full assembly. Use it only if the input itself is a single compatible shape. Each run needs a new destination. Horizontal views must be evenly spaced from 0° without a duplicate endpoint. Subsets must divide the captured view count evenly.

| Method | Views | Corner evidence |
|---|---:|---|
| `orbit` | 8, 12 or 24 | Projected widths from different directions |
| `box` or `fixed` | 4 | No cut, or 12% of the smaller section span |
| `gradient` or `canny` | 4 | Color steps or OpenCV edge responses, pooled across opposite faces |
| `learned` or `combined` | 4 | A trusted directional model via `--model`, alone or averaged equally with the color steps |

At a given height, let `a` and `b` be the absolute cosine and sine of the yaw angle. A section of width `w`, depth `d` and corner length `c` measured along an edge projects to `a w + b d − 2 c min(a,b)`. Four axial views give no information about `c` from silhouettes alone. Oblique views constrain it. The fitter solves the profile by least squares and selects two to eight common height stations. Each pair of rings defines planar strips. Display triangles do not add creases to the recipe.

The output includes `shell.json`, `shell.glb` and `fit.json` with the section coordinates in centimeters, input hashes, checks and JST time. Placement is relative to the capture center. Inspect topology and input overlap before using a shell. The exporter rejects empty or frame-clipped silhouettes, long gaps in edge support, invalid topology and any input view below 0.90 intersection over union (IoU). This last threshold is an input consistency check. Reserve unused elevations for an independent camera check.

## 3 · Inspect contours and quads

These checks use optional packages. Install only those needed in your environment.

```console
python -m pip install opencv-python-headless
python vision/mask_review.py orbit/part-001/000.png fitted/views/000.png contour
python -m pip install libigl
python vision/quad_review.py fitted/shell.json quads.json
```

- `--save-views` retains the reprojected cutouts in **fit order**. Match angles using `fit.json`. With eight out of 24 views, fitted index 1 corresponds to input index 3. Keep the camera and resolution identical.
- OpenCV compares positive alpha masks. `contour/overlay.png` marks missing pixels blue and excess red. `metrics.json` stores IoU and the mean and 95th percentile of nearest distances in both directions, in pixels. Four-connected inner contours include holes. A single empty mask receives the frame diagonal as distance. Two empty masks score IoU 1 and zero distance. [Distance transform](https://docs.opencv.org/4.x/d7/d1b/group__imgproc__misc.html) · [Canny](https://docs.opencv.org/4.x/da/d22/tutorial_py_canny.html)
- libigl measures the gap between the diagonal lines of each authored quad. `ratio` divides it by the mean diagonal length. `gap_mm` gives millimeters. `angle_deg` is the larger angle between face normals across the two possible splits. Locations use zero-based band and position, or facet index. The check skips end caps and non-quad facets. A zero count means no quads were checked. It leaves all vertices in place. [Quad planarity](https://libigl.github.io/tutorial/#planarization)

For a study, report missing outputs and compare methods on common parts. Keep results grouped by design. Additional views cannot reveal every concavity. See [visual hulls](https://cir.nii.ac.jp/crid/1361137044532595200), [multi-view recognition](https://arxiv.org/abs/1505.00880) and [PartNet](https://arxiv.org/abs/1812.02713) for the motivation behind separate silhouette and part checks.

## 4 · Check the top for a hidden opening

A level surface, a shallow pocket and a hole through a lid can have identical horizontal silhouettes. The optional OpenCV pass adds an overhead view and four views from 60° above the horizon. It supports **one** rectangular opening with four equal chamfers and vertical walls. A pocket must have a level floor. Check the result against additional views before using it.

Save this independent example as `make_lid.py`. It creates a 12 mm recess. Use the packages in section 3. The last command is an optional check.

```python
from pathlib import Path
from parts import Assembly, chamfered

def ring(z, inner=False):
    size = (4, 2.6, .4) if inner else (8, 6, .8)
    return [[x, y, z] for x, y in chamfered(*size)]

if Path("lid.json").exists() or Path("lid.glb").exists():
    raise FileExistsError("Choose a new name")

body = Assembly()
body.material("alloy", "A8B6C1", .32, .38)
body.group("lid")
body.skin("panel", "alloy", [ring(-2), ring(2), ring(2, True), ring(.8, True)], crease=1)
body.export("lid")
```

```console
python make_lid.py
python vision/turntable.py lid.glb horizontal --views 24 --size 256
python vision/shell.py horizontal envelope --views 24
python vision/opening.py capture lid.glb envelope detail --solid lid_panel
python vision/opening.py fit detail envelope recovered
python vision/quad_review.py recovered/shell.json recovered-quads.json
```

- **Capture** uses the source GLB only to render RGBA images and set the camera. Use the same selection as the horizontal fit. Omit `--solid` when the entire input is one part. Camera scale is constant across the five images. The top view has +Y up. Elevated views face the part from −Y, +X, +Y and −X, with +Z up.
- **Fit** reads only the five images, camera information, integrity checks and the previously estimated `fit.json`. A void in top alpha suggests a through-hole and assumes clear visibility along the vertical axis. Alpha errors can produce a false hole. For an interior color loop the solver pairs the far lip with the wall-to-floor edge in each inclined view. A height drop projects to the drop times the cosine of elevation. At least three measured shifts must agree within 1.5 pixels of their median.
- **Inspect** `recovered/result.json`, `shell.json` and `shell.glb`. Missing floor evidence keeps the estimated exterior unchanged and records the reason. Multiple openings, a crossing wall or a mismatched projection can stop the export. A very small, obscured or poorly lit feature can go undetected. The fit assumes an axis-aligned loop at least 24 pixels wide and tall. Paint, highlights and cast shadows may create misleading pairs of edges.

The automated [opening tests](../vision/test_opening.py) cover a flat lid, a blind pocket, an open hole, a painted loop and invalid inputs. A successful mask check alone cannot establish depth.
