**English** · [日本語](ja/guide.md)

# Modeling and comparison

[Index](index.md) / [Design](design.md)

## 1　Generate a loft

Create a small ungrouped probe with a fresh output name. For moving parts, see [mechanical assemblies](mechanics.md).

```bat
forge.exe probe.json probe.glb
python mesh.py probe.glb
```

![Orthographic views of the probe](probe.png)

Find a part by id in [probe.json](../probe.json). Successive rings form a solid around local Z.

| Field | Meaning |
|---|---|
| id / material | Unique part name and existing material name. Use 1–64 ASCII letters, digits or underscores |
| at | XYZ position in centimeters, right-handed Z up |
| rings | Increasing [height, X radius, Y radius] values with optional trailing X and Y offsets |
| rotate | XYZ rotations in degrees, applied in order. Defaults to zero |
| segments | 3–512 samples per ring. Default 32 |
| power | 1 for a diamond, 2 for an ellipse, 4 or more for rounded rectangles. Maximum 16 |

Place narrower rings near the ends to form chamfers. Radii must be at least 0.001 cm. The generator caps both ends. Use opaque PBR materials following the sample. Export groups parts by material under one Model node. To change a generated part independently, edit the source JSON. forge.exe overwrites an existing output.

## 2　Edit a GLB

Run python mesh.py input.glb to inspect names and bounds. Local coordinates precede node transforms and can differ from scene dimensions. GLB usually uses meters and Y up. Save this taper as edits.json and try it on the `probe.glb` from step 1.

```json
[{
  "node": "Model",
  "pivot": [0, 0, 0],
  "profile": {"along":"y", "across":"x", "knots":[[0.3,1],[0.66,0.85]]},
  "scale": [1,1,1],
  "rotate": [0,0,0],
  "move": [0,0,0]
}]
```

Each knot is [position, multiplier]. Scale varies linearly between knots and stays constant beyond each end. Operations apply taper, positive scale, XYZ rotation in degrees and translation in that order. The default pivot is the local bounding box center. Provide one operation per node. Name both sides explicitly. Children do not follow vertex edits. Start each trial with the original GLB and a new output name.

```bat
python mesh.py probe.glb edits.json edited.glb
```

## 3　Compare silhouettes

Place white-on-black masks next to views.json. Each camera looks toward the origin from the specified axis. The origin is the pixel position of the world origin measured from the top left. The comparison converts masks to grayscale and uses pixels above 127 as foreground. Alpha is ignored.

For mechanical assemblies, the GLB camera directions are `x` for front, `-z` for left, `-x` for rear and `z` for right, with `y` up. For a plan view set `eye` to `y` and choose a perpendicular `up` such as `-x`. Set `px_per_unit` to the reference pixels per meter. If the drawing uses different scales along its axes, supply a `[horizontal, vertical]` pair. Keep a uniform-scale comparison too. The pair of views below is for the probe.

```json
[
  {"eye":"z", "origin":[320,440], "px_per_unit":600, "mask":"front.png"},
  {"eye":"-x", "origin":[320,440], "px_per_unit":600, "mask":"side.png"}
]
```

```bat
python compare.py probe.glb views.json before.png
python fit.py probe.glb views.json fitted.glb
python compare.py fitted.glb views.json after.png
```

Gray marks overlap, orange marks excess geometry and cyan marks missing coverage. If clipped is true, add margins and repeat both measurements with identical calibration. extra_by_node ranks visible parts by excess pixels. Missing areas have no assigned part. Editing and comparison commands refuse existing outputs. The generator-specific preview.py overwrites its PNG.

## 4　Inspect alignment by part

Generate a local HTML report from the same views. By default it compares the foreground masks with shaded renders of the GLB.

```bat
python overlay.py probe.glb views.json masks.html
```

Drag the divider in Split mode. Use Blend to adjust opacity and Difference to show excess geometry in orange and missing regions in cyan. Pick a part in the list, or select it on the image in Blend or Difference mode. The highlight uses the visible pixels of the projected GLB.

For a sheet with several views, add six integers such as `"panel":[40,10,500,460,30,10]` to every view. The first four give the left, top, width and height on the sheet. The last two place that rectangle at the specified left and top within the mask. Use pixels at the same scale in the sheet and mask. Pass a PNG or JPEG with `--sheet`.

```bat
python overlay.py probe.glb views.json aligned.html --sheet reference.png
```

**The full sheet is embedded.** Keep generated reports private when using private art. Only the camera and foreground masks affect the measurements. The drawing colors and slider position have no effect on the score.
