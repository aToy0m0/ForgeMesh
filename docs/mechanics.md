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
| `panel`, `block`, `rod` | Extrude a polygon, build a chamfered block or align a beam between two points. A `bevel` or `corner` above the limit is an error that states the maximum. |
| `turn`, `barrel` | Revolve a station and radius profile, or create a cylinder with optional bevel and bore. An `edge` above the limit is an error that states the maximum. |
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
  "anchor": "Base",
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
- Set the optional `anchor` to the name of one rigid body to require a measured connection path for every group. Only passing `links` count. Parenting and proximity alone cannot connect a part. Follow `bind.mounts.via` toward the anchor or inspect `unmounted` for groups with no path. Omit this field for deliberately separate objects.
- `ground` can list one or more contact groups in a single-root assembly. The lowest contact stays at its rest height. The root cannot also receive a manual translation. Other parts below the support plane raise an error. Use the [timed motion check](contact.md) to test horizontal slip and support margins.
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

Use Exploded view to move group centers apart. Select a part to see a dashed line from its original pivot to the display position. Reset restores the assembly. Gap measurements and warnings always use the assembled pose. Display offsets do not test a removal path.

## Check between poses

A narrow stop can pass through a moving arm between two samples. After a successful assembly, run a separate check for pairwise clearance on each path from rest to a named pose.

```bat
python swept.py demo/assembly/model.glb --checks demo/checks.json --mm 0.05 --depth 14
```

`--mm` is the minimum distance between any two groups. Intentional surface contact will also be flagged. The checker compares the measured midpoint gap to a bound on movement over the interval. It removes shared parent motion, accounts for joint reach, slide travel and driven link rotation, then bisects intervals that remain uncertain.

- `contacts` reports a pair, a path fraction from 0 to 1 and the measured gap when it falls within the threshold plus a 0.0001 mm numerical margin. Each pair has one witness. It may occur after contact began.
- `unresolved` gives the first uncertain interval and count per pair at the depth limit. A nonempty list in either category produces exit code 1. Increasing `--depth` within 0–20 can significantly increase runtime.
- This is a numerical check of inter-group clearance along the specified curves. The ordinary sample checks still handle upper mounting gaps, stroke limits and floor contact. The result does not cover arbitrary joint combinations or subsequent edits in the engine.

## Rebuild from an agent

```bat
python project.py workshop --lamp --axes
python project.py revision --recipe workshop/recipe.json --checks workshop/checks.json --name Lamp --steps 24 --clearance 0.05
```

The first command creates an editable recipe and checks. Skip it if you already built the workshop in the README. After each edit, choose a fresh output directory.

- Exit code 0 and a true `ok` field indicate success. Inspect `summary.json`, `review.html`, `assembly/model.glb`, `SM_Lamp.glb`, `static-audit.json` and `rig/rig.json`.
- Add `--clearance` to check between poses on named paths. Add `--axes` to include trials up to each positive and negative joint limit and reject failed samples. Run `present.py` separately to inspect failing poses.
- Add `--views` and optionally `--sheet` to include [reference alignment](guide.md) in `alignment.html`. The score is informational.
- On a failed check, read exit code 1 and the JSON fields `stage` and `report`, or `error`. Output becomes visible only after all stages finish. Alongside channel and seam checks, the static audit rejects triangles with an altitude below 0.001 mm. This threshold does not measure wall thickness.
