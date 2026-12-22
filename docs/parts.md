**English**　/　[日本語](ja/parts.md)

# Read a drawing one plate at a time

[Guide index](index.md)　·　[Surface details](finishes.md)　·　[Section cuts](inspection.md)

![One folded cover under two key lights and its profile. A and C are ridges, B is a valley.](folds.png)

Two ridges can cast a dark band that looks like a slot. A change of light helps distinguish the two. In the cover above, **A** rises by 56.31°, **B** dips by 37.87° and **C** rises by 63.43°. All three lines live on one continuous surface.

## Trace what the camera can see

1. Keep the full drawing and its scale. Isolate the visible pixels of a plate in a grayscale or transparent PNG. Record the crop's top left in the full view. Preserve holes where a foreground object hides the plate.
2. Follow each line to both ends. An outline, a change of slope, a recessed mark, an overlapping part and a cast shadow suggest different geometry. Record alternatives when a single image is ambiguous.
3. Give each plane a boundary. A short top joined to two slopes can continue into the next face without a long horizontal seam. Insert only edges supported by the other views or by the chosen construction.
4. Check the mounted plate at the original scale. Turn the key light, inspect a section, and test the adjacent joints. A high silhouette score alone says little about relief.

## Measure the brightness across a line

Before modeling, pick two points along a straight part of the trace. The following commands read ridge A in the two renders above.

```bat
python line_profile.py docs/folds.png 219 120 116 226
python line_profile.py docs/folds.png 740.5 120 637.5 226
```

Coordinates start at the top left. The first pixel center is (0.5, 0.5). Positive offsets point to the right of a downward trace. Reversing the endpoints reverses the profile. Use the original image where a cutout would cross transparency.

The JSON output contains half-pixel offsets and the median brightness `signal` across 31 evenly spaced stations along the middle 52% of the trace. `low` and `high` give the first and third quartiles. The script uses bilinear sampling and weights the original 8-bit red, green and blue channels by 0.2126, 0.7152 and 0.0722. The default span is four pixels either side. Set `--radius` to an integer from 1 through 32.

At the ends of the first profile, brightness increases from about 129 to 158. In the second it increases from 109 to 129. The geometry is the same. Use the profile to locate a transition, then check the direction and angle of the fold on a section.

## Build a folded cover

After [building ForgeMesh](../README.md), run this Python example from the project root with a fresh output directory. The coordinates are in centimeters. Each shared edge uses the same two point indices.

```python
from pathlib import Path
from parts import Assembly
from solid import Solids

out = Path("cover")
out.mkdir()
a = Assembly()
a.material("enamel", "d68942")
a.group("Cover")
profile = [(-8, 0), (-5, 3), (0, 2), (4, 4), (8, 1)]
points = [[x, y, z] for x in (-5, 5) for y, z in profile]
faces = [[i, i + 5, i + 6, i + 1] for i in range(4)]
a.fold("shell", "enamel", points, faces, [0, 0, -0.8])
stats = a.export(out / "source", measure_folds=True)
for edge in stats["parts"][0]["fold"]["edges"]:
    if "angle_deg" in edge:
        print(edge["vertices"], edge["kind"], round(edge["angle_deg"], 2))
Solids(out / "source.glb").write(out / "model.glb", face_sources=True)
```

`back` translates the entire sheet. The generator closes the outer rim and leaves shared folds free of internal walls. Reversing the whole winding or reflecting the frame preserves the reading. Keep each facet planar, use a consistent loop order, and ensure the projection along the backing direction is one simple sheet. Split twisted polygons at a real bend. Cut openings after forming the solid.

You can also inspect an existing recipe with `forge.exe cover/source.json --measure-folds`. To export a GLB in the same call, pass its path before the flag. Each folded part has an optional `fold` report.

| Field | Reading |
|---|---|
| `facets` | Input order, outward normal in author coordinates, area in cm² and the absolute projection of the backing vector onto that normal in cm |
| `edges` | Point indices, neighboring facet indices and length in cm. A boundary has one facet and the kind `rim`. |
| `angle_deg` | The signed turn between adjacent face normals. Positive is a ridge, negative a valley, zero a flat join. Magnitudes below 0.0001° round to zero. Rim edges omit this field. |

These measurements describe the source faces before boolean operations. The normal projection is the distance to the translated plane. Near a rim, hole or recess, [cut the finished assembly](inspection.md) to measure the remaining material. A rounded bend has several short turns. Compare the normals of its two broad faces to read the overall angle.

```bat
python studio.py cover/model.glb cover/key.png --eye 1 0.46 0.59 --lighting softbox --light-angle -40 --size 692 422 --aa 2 --rays 12
python studio.py cover/model.glb cover/return.png --eye 1 0.46 0.59 --lighting softbox --light-angle 145 --size 692 422 --aa 2 --rays 12
python studio.py cover/model.glb cover/strip.png --eye 1 0.46 0.59 --lighting strip --light-angle 145 --size 692 422 --aa 2 --rays 12
```

The strip preset adds two narrow, reflected light panels to the softbox. Change the angle and track the bright band as it crosses a bend. Its position follows the shaded normal, and rough paint spreads and weakens the reflection. With rays enabled a blocked mirror ray hides the band. A bright stripe alone does not identify a ridge. Use the signed turn and a cut through the finished part to tell which way it folds.

The key rotates counterclockwise in screen degrees. Keep the camera fixed. After solid operations, check the group's [normal split angle](finishes.md) if a geometric fold looks smooth.

## Compare the visible surface

For a reproducible top view, create a 160 × 100 white mask. Save the JSON below as `cover/views.json`.

```bat
python -c "from PIL import Image; Image.new('L',(160,100),255).save('cover/target.png')"
```

```json
[
  {
    "eye": "y", "up": "-x", "origin": [100, 70],
    "size": [200, 140], "px_per_unit": 1000,
    "parts": {
      "plate": {
        "sources": ["Cover_shell"],
        "masks": [{"file": "target.png", "offset": [20, 20]}]
      }
    }
  }
]
```

```bat
python part_views.py cover/model.glb cover/views.json cover/comparison
```

The example covers 16,000 pixels and returns an IoU of 1.0. Change the offset to [24, 20] and use another output directory. The fixed score falls to about 0.951. The measured shift is [4, 0] and the centered score is still 1.0.

- Use [GLB camera axes](guide.md) and pixels per meter. The origin marks world zero in the image. Offsets are in pixels from the top left of that view. Paths are relative to the JSON. Grayscale or alpha values above 127 select pixels.
- Enable `face_sources` in the assembly checks, use `solid.py --face-sources` or pass `face_sources=True` to `Solids.write`. The assembly retains each surviving source as a triangle span in `primitive.extras.forgeMeshFaceSources`. Each span stores the input ID, first triangle and count within that primitive. Run the comparison before baking.
- `view-00.png` is a 16-bit source-ID map after depth testing. Zero is background. Read `source_ids` in `scores.json` to decode it. Run once with an empty `parts` object to list IDs. Combine several sources and masks for an assembly such as a panel with an inset.
- Inspect `missing`, `overlap`, `extra` and `iou` at fixed registration first. `shift_px` translates the projected centroid toward the mask centroid to the nearest integer. `centered_iou` uses the original areas even after a shift off the canvas. A hidden projection gives null for both diagnostics. A projection touching the image edge sets `clipped`.
- A source with no surviving faces cannot be selected. A surviving surface may still be hidden in one view. Keep cutouts, recipe labels, score reports and inspection pages local for private designs.

## Move two joints together

With the [lamp demo](../README.md) already built under `demo`, sample both directions of travel together.

```bat
python paired.py demo/assembly/model.glb demo/checks.json Yoke Head demo/paired.json --intervals 12 10
```

Each axis includes both endpoints and the neutral position. The tool checks the Cartesian product, preserves followers and holds the remaining independent drivers at bind. Inspect the two values, overlap bounds and missing attachments for each violation. This grid samples combinations. Use the [path clearance check](mechanics.md#check-between-poses) for the spaces between samples on a defined motion.
