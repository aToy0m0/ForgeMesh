---
name: forgemesh-mecha
description: Model articulated mecha in ForgeMesh from reference art. Use this Astra 6.3 workflow to recover individual armor faces from several views, interpret ridges and recesses, inspect fitted joints, refine metal finishes, or verify posed and exported meshes.
---

# ForgeMesh mecha

Use Astra 6.3 to interpret the drawing and author the part definitions. Use ForgeMesh to build, measure and render the geometry. Run tools from the ForgeMesh root. Keep the source art intact and work in a fresh output directory.

Read the illustrated forearm example in [English](references/white-armor.md) or [日本語](references/white-armor.ja.md) when reconstructing surfaces. For commands, see [the ForgeMesh guides](../../../docs/index.md).

## Establish a common frame

- Match view order, handedness, camera axes, ground line, origin and scale. Anchor the same landmarks across views before shaping anything. Record disagreements in the drawing. Hold registration fixed during comparisons.
- Fix pivot locations, neighboring parts, movement limits, mounting tolerances and foot contacts. Spend detail on visible surfaces. Add backing and joint structure where they support the silhouette, close exposed gaps or enable the motion.

## Work one plate at a time

1. Choose the smallest independently readable panel. A helmet can start with the visor over one eye. Follow it to one corner where it fits the temple. Repeat the following checks for **each panel and each critical junction**.
2. Record the visible contour, corners, shared edges and ordered face loops in original pixel coordinates. Keep origin offsets for every crop. Match each face and its edge endpoints across front and profile by height, neighbors and visibility. Mark hidden boundaries and uncertain depth explicitly. Use the other views to constrain them.
3. To resolve ambiguity, inspect a native-resolution mask of the plate, a separate cutout of each face and a tight detail of the junction. Preserve occlusion. Treat generated separations as interpretations and take measurements on the source.
4. Trace each line to both ends. Distinguish outline, ridge, valley, exposed thickness, seam, shadow and surface mark. Use `line_profile.py` to locate a brightness change. Sketch the fall of the two adjacent faces and test the inferred depth against another view.
5. Before making solids, show the user a rotatable preview of just the vertices and lines. Keep reference points and inferred points distinguishable. Orbit to inspect the far side, then reproject into both source views. Check for crossed edges, missing corners, reversed loops and edges that belong to the adjacent panel. Correct the coordinates and repeat the check before filling the faces.
6. Build the broad planes with shared vertices using `Assembly.fold`. Close the rim, shape the return and fit its seat. Resolve facets and normals before adding bevels, insets and paint. Inspect the free plate from below, behind and obliquely.
7. Fit the plate. Compare its depth-tested projection in `part_views.py` to the masks at fixed scale. Move a strip light across it. Cut the assembled mesh through the corner and on both sides with `slice_mesh.py`. Check lip height, step, clearance and contact with its neighbor. Resolve any unintended overlap, void or floating edge before repeating on the next panel.

## Use depth to place corners

Follow the outer rim across views. A raised center and two wings can share one uninterrupted sheet. Look for a gap, a visible edge thickness or independent motion before splitting them. Keep each broad quad free of diagonals.

When depth is available, [fit the planes directly](../../../docs/depth-planes.md) before step 5. Calibrate relative depth with landmarks in a second view. Mask occlusions and reuse shared vertex IDs. Use `--scan-radius 4 --draft` to inspect both rows and columns through each face. Retain interior samples and interval endpoints. Break the profile at gaps. Check a possible ridge or valley on neighboring sections and another view before adding an edge. Keep paint marks within one polygon.

Check the interior count used by the fit, then inspect the normals and shared corners from the side. Replace only the interior heights with their weighted mean while keeping the contour and calibration fixed to measure sensitivity. Test accuracy separately with a view or landmarks held out of the fit.

## Verify the assembly and delivery

- Check attachment paths and move neighboring joints together with `paired.py`. Inspect intervals on the intended path with `swept.py`. Report untested or unresolved ranges.
- For a step, shift the pelvis over the support foot before lift. Check the projected center of mass, sole contact and foot drift separately. State the mass assumptions. Inspect loaded poses and transitions.
- Compare painted armor and exposed alloy under the same lighting. Preserve readable folds as the light turns.
- Reopen the exported GLB. Verify units, axes, normals, parts and pivots. Render matching views from the saved mesh and label any posed view separately. Distinguish source observations, inferred depth and mesh measurements. State which poses and engine imports were actually checked.
