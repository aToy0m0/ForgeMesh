**English** · [日本語](ja/design.md)

# Design and verification

[Index](index.md) / [Modeling guide](guide.md)

![Local processing pipeline](pipeline.png)

## Data flow

- forge.cpp reads cross sections with RapidJSON and joins consecutive rings with triangles. Cap rims use separate vertices. Side normals average adjacent face normals. Input is limited to 8 MB and two million generated vertices.
- mesh.py handles the GLB scene and buffers. surface.cpp evaluates the taper and adjusts normals for its slope. Edits append new attributes, preserving the original binary payload. Repeated exports from previous outputs increase file size.
- compare.py composes node transforms and uses the depth buffer in surface.cpp to identify visible parts. Intersection over union (IoU) divides the number of overlapping foreground pixels by the number in either mask. It cannot judge internal grooves, materials or shading.
- fit.py holds height fixed and estimates horizontal scale around the world origin, testing 75 through 125 percent in one percent increments. It writes a parent scale. This can distort round parts. Reproject the output and check assemblies separately.
- joints.py samples rigid motion. clearance.cpp builds bounding volume hierarchies to prune triangle pairs before measuring surface separation. See [limitations](joints.md).

## Input contract

Use trusted local files, one embedded buffer, tightly packed float32 positions and normals, and indexed triangles. Skins, morph targets, animation, compressed geometry, per-instance edits to shared meshes and tangent regeneration are unsupported. The generator does not create UVs. Convert proprietary formats to static GLB first. Keep private assets outside this repository.

## Tests

After building, run python test.py for generation, dimensions, rejection paths and output protection. Run python test_views.py for synthetic silhouette recovery, GLB reload, normals and overwrite refusal. Run python test_joints.py for analytic distances, brute-force comparisons and motion samples. These tests do not establish fidelity to a particular drawing.

## Branches

Start feature/* from develop. Merge tested features back to develop. Use release/* to verify a clean build and review public files before merging into main. Synchronize fixes back to develop. Start urgent fixes on hotfix/* from main and integrate them into both branches.
