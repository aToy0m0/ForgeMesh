**English**　/　[日本語](ja/finishes.md)

# Armor surfaces and metal finishes

[Index](index.md)　/　[Geometry](mechanics.md)　/　[Contact and motion](contact.md)

![A lamp with an orange housing, the same lamp finished in bronze, and a tilted frame](finishes.png)

## Try the editor

After the [build](../README.md#build-the-lamp), use a new folder.

```bat
python lamp_study.py study
```

Open `study/finish.html` in a browser with WebGL 2. Click the housing or choose **enamel** from the menu. Select **Titanium**, change the roughness and orbit the lamp. Choose **Original** to compare the plain bake. **Revert slot** restores the recipe that was packaged with the page. Drag to rotate, Shift-drag to pan and scroll to zoom.

**Save recipe** writes all material settings to a JSON file. **Load settings** takes a complete set of slots saved by this editor. **Save GLB** exports the full model with the current material settings, even while isolating one slot or previewing the original. Lighting and camera changes stay in the preview. A downloaded recipe can also drive the command line or a moving assembly.

All geometry and swatches are embedded. Keep the page with the same people who can access the model. Changes live in memory until you save them.

## Check the shape first

1. Fix camera scale and foreground masks in [the comparison guide](guide.md). Use `python contours.py model.glb views.json edges.json --band 8` for eight-pixel bins. Positive edge distances indicate excess material. Negative distances indicate missing material. Inspect `peak_node`, the worst visible edge owner, alongside the median in millimeters. Lines occupied by just one mask are listed separately. A clipped reference can make the edge measurement misleading.
2. Once the main volumes fit, inspect oblique views. Leave a shadowed return behind a visible joint and move the joint through its range. Check that the edge catches light, has clearance and conceals only the intended parts. The silhouette score cannot distinguish an engraved line from a blank panel.
3. Cut a seam into a single group when both sides move together. Separate plates that must move apart into linked rigid groups.

This example drapes a shallow groove across a curved shell. Coordinates, spacing, width and depth are in centimeters. Run it as Python from the toolkit root.

```python
from parts import Assembly, Y, Z
from trace_path import surfaces, trace

a = Assembly()
a.material("coat", "dadcde")
a.material("trim", "273441")
a.group("Shell")
a.barrel("Body", "coat", -Y*10, Y*10, 6, 0, 64)
skin = surfaces(a)
guide = [[-4,-6,0], [4,0,0], [4,5,0]]
path = trace(a, skin, guide, Z, spacing=1)
a.groove("Access", "trim", path, Z, width=.18, depth=.13, floor_ratio=.6)
a.export("shell")
```

```bat
python assemble.py shell.json panel --strict
```

Reuse the same pre-cut snapshot for nearby lines. A missed ray or a large depth jump stops projection. Shorten the path at a silhouette or split it across sides. Inspect the finished groove in [section](inspection.md). In `checks.json`, `"normal_angle_degrees": {"Shell": 24}` controls normal splitting after boolean operations. A single number applies to every group. The default is 33 degrees. Check reflections across the bevels and inspect the exported normals.

## Use a finish recipe

Start with a plain, static ForgeMesh bake that has one UV accessor and one primitive for each material. The CLI accepts just the slots you want to change.

```json
{
  "enamel": {"preset": "bronze", "repeat": 4},
  "slate": {"preset": "gunmetal", "color": "243b49", "repeat": 8},
  "alloy": {"preset": "steel", "repeat": 6},
  "titanium": {"preset": "titanium", "repeat": 7}
}
```

| Setting | Meaning |
|---|---|
| `preset` | `titanium`, `steel`, `gunmetal`, `aluminium`, `bronze` or `enamel`. Explicit values override the preset. |
| `color` | Six sRGB hex digits. The GLB stores the linear factor. |
| `metal`, `rough` | Factors from 0 to 1. Try low metallic on painted areas, then expose metal selectively. |
| `pattern` | `satin`, `brushed`, `cast`, `weathered` or `none` |
| `relief` | Normal map scale, 0 to 2 |
| `repeat` | UV scale, 0.05 to 20. A larger number makes grain finer. |

```bat
python finish_editor.py study/SM_Lamp.glb adjust.html --recipe study/finish.json
python alloy.py study/SM_Lamp.glb alloy.glb --recipe study/finish.json
python alloy.py study/swing/rig coated --recipe study/finish.json --size 256
python studio.py coated frame.png --pose Swing --step 24 --ground --aa 2
```

`finish.cpp` generates repeatable tiles for base color, roughness and metallic channels, and tangent-space normals. Each pattern shares one set of three embedded PNGs per GLB. The roughness and metallic texture stores roughness in green and metallic in blue. The red channel is reserved. Sizes must be powers of two from 32 to 2048. Defaults are 512 and seed 17.

Rig mode preserves local pivots, parents and frame keys. All requested names must occur somewhere in the set. Planar UV projection is local to each part, so a stroke can change direction at a projection seam. Record the recipe, seed and resolution with the plain bake. Reapply changes to that original. Only generated sets with the supported embedded maps can be replayed in the CPU studio.
