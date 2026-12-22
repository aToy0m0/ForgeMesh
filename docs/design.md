**English**　/　[日本語](ja/design.md)

# Design and verification

[Index](index.md)　/　[Mechanical assemblies](mechanics.md)

![Local processing pipeline](pipeline.png)

## What is checked at each stage

1. `forge.cpp` and `sections.h` connect section loops, split normals at creases and write indexed GLB geometry. RapidJSON reads a recipe up to 64 MB. The generation budget is two million vertices.
2. `solid.py` applies boolean operations and marks surface regions within each rigid group. Assembling parts into the same group makes them one solid. Preserve moving interfaces as separate groups so the checker can measure them.
3. `motion.py` reloads the written GLB. It checks each group and tests pairs of groups for volume overlap. `clearance.cpp` uses a hierarchy of bounding boxes to prune triangle pairs for surface distance tests. `joints.py` can measure a separate insertion path on selected meshes.
4. `compare.py` projects world-space triangles with a depth buffer from `surface.cpp`. Intersection over union (IoU) divides the shared foreground area by the total area covered by either mask. Grooves, color and shading inside the outline are invisible to this score.
5. `studio.cpp` renders static views on the CPU. `present.py` embeds the actual triangles, sampled transforms and diagnostics into an offline viewer. `bake.py` and `rigid.py` prepare static and per-pivot files for [Unreal Engine](unreal.md).

6. `finish.cpp` builds surface tiles. `alloy.py` embeds them in baked GLBs. The [material editor](finishes.md) keeps its own local copy of the original bake to avoid compounding edits.
7. `balance.py` measures volume moments and a support polygon. `clip.py` checks a [time series](contact.md) and `rig_studio.py` replays the exported pivots, rotating the tangent frame with each part.

For [folded plates](parts.md), `folded.h` closes the connected sheet and optionally reports signed angles. `part_views.py` reads source labels from the evaluated triangles. `paired.py` tests simultaneous positions of two independent drivers. Exercises include `test_folded.py`, `test_part_views.py`, `test_paired.py` and `test_studio.py`.

## Supported data

Use trusted local files. The editor in `mesh.py` expects a GLB with one embedded buffer, tightly packed float32 positions and normals and indexed triangles. Skins, animation tracks, morph targets, compressed geometry and independent edits to shared meshes fall outside this workflow. Editing appends attributes and preserves the old binary payload. Start each revision from the original. Tapering adjusts normals for the slope. Edit before baking UVs and tangents.

`fit.py` estimates horizontal scale around the world origin in one percent increments from 75 to 125 percent. It writes a parent scale, which can distort round parts. Compare again, then edit the source and check the mechanism at the new dimensions. Keep private assets and generated pages outside this repository.

## Reproduce the tests

After the [build](../README.md), use the active Python environment from PowerShell in the same directory.

```powershell
python test.py
if ($LASTEXITCODE) { throw 'Generation failed' }
Get-ChildItem -File test_*.py | ForEach-Object {
    python $_.FullName
    if ($LASTEXITCODE) { throw $_.Name }
}
```

The tests cover projection, lofts, geometric failure cases, rigid transforms, solid and channel checks, report generation, rendering, export and overwrite protection. Run the [editor walkthrough](unreal.md) separately for import and playback. Sampled tests cannot certify every intermediate pose.

## Branches

Start `feature/*` from `develop`. Integrate tested changes into `develop` and check a clean build and the public file inventory on `release/*`. Merge the release into `main` and synchronize `develop`. Integrate urgent `hotfix/*` changes from `main` into both branches.
