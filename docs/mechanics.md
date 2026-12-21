**English**　/　[日本語](ja/mechanics.md)

# Mechanical assemblies

[Build the lamp](../README.md)　/　[Reference fitting](guide.md)　/　[Unreal export](unreal.md)

A recipe describes surfaces in author coordinates. A second JSON file tells ForgeMesh which groups may move and how closely they should fit. Start with the [lamp](../lamp.py) and change one constraint at a time.

![The lamp in four views](lamp-views.png)

## Build the surfaces

In `parts.py`, create an `Assembly`, register materials, then declare groups in parent-first order. The positive X axis points forward and Z points up. Distances are centimeters unless a field says otherwise. Group pivots and section points use absolute positions at rest. The GLB stores pivot-relative meshes and a parent hierarchy in meters with Y up.

| Method | Geometry and intent |
|---|---|
| `skin` | Connect lists of 3–512 corresponding XYZ points. Keep vertex order consistent. Use at least two sections, or three for a closed loop. A crease angle controls side normal splits. |
| `panel`, `block`, `rod` | Extrude a polygon, build a chamfered block or align a beam between two points. |
| `turn`, `barrel` | Revolve a station and radius profile, or create a cylinder with optional bevel and bore. |
| `tube` | Sweep a circular cross section through tangent bends. Leave room for the bend radius on both adjacent segments. |
| `frame`, `use` | Switch coordinate frames or return to an existing group. A reflected frame mirrors new geometry. |
| `surface_anchor` | Interpolate on an actual section triangle and return its outward normal to seat a fitting. |
| `pitch_path` | Place an evenly spaced pattern on a closed polyline. |

The raw GLB from `forge.exe` includes cutting and marking volumes. Inspect the **finished** GLB from `assemble.py`. For each group, the local name supplied to `Assembly` selects the operation. In JSON, put the prefix after the group name, as in `Yoke_CUT_HoleA`.

1. Regular parts form a solid union.
2. `CUT_` removes pockets and openings.
3. `ADD_` joins inserts after the cuts.
4. `PAINT_` tags the portion of the outer surface inside a stencil. Stencils run in name order. Material changes preserve the volume.

An empty socket that opens to the outside is valid. A completely enclosed negative shell triggers the cavity check. A component can lose all visible faces when another component covers it. Use `--strict` to reject this, including unused cutters and paint masks.

## Constrain motion

This subset of the lamp checks is sufficient to build a single pose.

```json
{
  "limits": {
    "Yoke": {"type":"hinge", "axis":[0,0,1], "range":[-75,75]},
    "Head": {"type":"hinge", "axis":[0,1,0], "range":[-36,34]}
  },
  "links": [["Base","Yoke",0.35,1.2], ["Yoke","Head",0.35,1.2]],
  "poses": {
    "Focus": {"Yoke":{"angle":-34}, "Head":{"axis":[0,1,0],"angle":26}}
  }
}
```

- `hinge` uses signed degrees. `slide` uses a local displacement such as `{"move":[0,0,3]}` in centimeters. Ranges include zero. Axes are local to the parent rest frame. When `limits` is present, omitted joints are fixed except for driven endpoints and floor compensation.
- A link can specify `[a,b,max_mm]` or `[a,b,min_mm,max_mm]`. A gap outside the inclusive band fails the check. Choose limits for each interface. The lamp values only apply to this example.
- `ground` can list one or more contact groups in a single-root assembly. The lowest contact stays at its rest height. The root cannot also receive a manual translation. Other parts below the support plane raise an error. This does not constrain horizontal foot slip or balance.
- `struts` takes entries such as `{"sleeve":"Outer","rod":"Inner","axis":[0,1,0],"range_cm":[8,14]}`. Use two unique leaf groups on separate mounts with the two mounting pivots as origins. Each endpoint rotates to follow the other in the prescribed plane. The distance between origins must stay in range. Author the tube, recess and rod geometry yourself and include mate checks.

## Read the results

```bat
python motion.py demo/assembly/model.glb --mm 2
python studio.py demo/assembly/pose_Focus.glb focus.png --eye 1 0.7 0.3 --ground --aa 2 --rays 8
python diagnose.py demo/assembly/model.glb --mm 0.001
```

| Evidence | How to act on it |
|---|---|
| `topology`, `components` | Look for boundary edges, collapsed faces, reversed normals, self-crossing triangles or separate pieces within a group. |
| `enclosed_voids` | Inspect the reported volume and bounds of inward-facing closed shells. |
| `overlaps_mm3`, `overlap_bounds` | Change geometry or travel at the named pair. Bounds are in author-space cm. The overlap threshold is 0.001 mm³. |
| `near_mm`, `attachments` | Proximity alone is informational. Explicit links carry the pass criteria. |
| `poses`, `violations` | The assembler lists failed steps and refines the first sampled transition by ten bisections. A collision that begins and ends between samples can escape detection. |
| `diagnose.py` | Inspect duplicate faces, unmatched edges, abnormal normals, collapsed UVs and tangent errors. UV and tangent checks run only on channels that exist. The thin-triangle threshold measures altitude in mm. |

Use `present.py --axes` with the same checks to add individual joint trials. The viewer uses self-contained data and WebGL 2. It falls back to a still image if WebGL 2 is unavailable. Orange back faces in section mode are a display aid. No geometry is modified.

The checks describe a visual model. They do not establish physical strength, mass balance, manufacturing tolerances or a collision-free continuum.
