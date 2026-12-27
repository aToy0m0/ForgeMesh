**English**　/　[日本語](white-armor.ja.md)

# Follow one fold into its seat

[Skill](../SKILL.md)　·　[ForgeMesh](../../../../README.md)　·　[Build a folded plate](../../../../docs/parts.md)

Start with the left forearm in the second view. The shape to recover is the white plate running from the small red inset to the wrist. Its lower edge turns under the neighboring armor.

![AI-generated reference drawing in front, left, rear and right views](drawing.png)

## Locate a plate, a face and a junction

Keep the original 1774 × 887 grid. Coordinates below start at the upper left. The first pixel center is (0.5, 0.5). Record the visible plate in an 84 × 84 window starting at (664, 244). Mask its neighbors and retain every visible pixel at the original scale.

Assign each face an ID. Record the corners in order, the shared edges, the neighboring face across each edge and which side of the edge turns away. Check corresponding heights and endpoints in the front and side views. A face can narrow to a line or disappear entirely. Mark unresolved edges as inferred.

Before filling the faces, share a rotatable view of the vertices and edges. Orbit behind the shell to find any vertex sitting on the wrong plane. Return to the front and profile and check each closed boundary against the drawing. Use the face cutouts below when the adjoining planes are hard to separate.

![Five isolated face regions from the drawing and the corresponding visible surfaces on the model in profile and front views](faces.png)

- **A and B** form the crown and narrow side. Follow the short top and two sloping edges of an open trapezoid. An arch occupies the long side. Keep that opening free of a horizontal seam.
- **C** bridges the crown and wrist. Its bright diagonal rises toward the viewer, then turns under the arch.
- **D and E** taper into the wrist. A shallow valley starts at the dark notch. The outer edge folds away into a narrow bevel.

The colored mesh faces show what survives the depth test after fitting. A and B turn away in the front view. Follow C and E along the outer edge. Their width helps constrain the depth. The drawing and mesh still differ around the front edge, so keep the camera fixed when refining it.

## Test the line reading

Run the following command from the repository root with the [Python dependencies](../../../../requirements.txt) installed.

```sh
python line_profile.py .agents/skills/forgemesh-mecha/references/drawing.png 711.75 260.35 721.1 277.38 --radius 4
```

The median brightness peaks near 235.5 at a half-pixel offset, with values around 221 on either side. This locates the highlight. To decide the fold direction, inspect the plane orientations and the section under a second light.

![Plate cutout, inferred edges, underside, installed surface and measured section at image row 274](folds.png)

On this mesh, the two ridges turn by 30.2° and 39.4° and the valley by 15.2°. Those angles come from the broad face normals. Keep the dark return deepest near the arch and taper it toward the wrist. Cut a small recess for the red window, then check that it stays seated when the light moves.

## When a depth map is available

Trace the rim in the next view before deciding how many parts it contains. A ridge on a continuous plate shares vertices on both sides. Use [the depth tool](../../../../docs/depth-planes.md) to fit one plane per polygon, hide occluded samples and rotate the surface before adding thickness. Compare the fit with a constant-depth input under the same constraints to isolate the effect of the map. Keep a separate view for checking the result.

## Measure one point after fitting

Take a second window of 32 × 32 pixels from (700, 261). Its center at (716, 277) lies over the end of the support. Look under the isolated plate, turn it over and hide it to inspect the seat. Restore the full assembly for the cut.

![Source detail, installed plate, exposed support and reverse face. A section through the marked point gives a gap of 0.95 mm along the view axis.](seat.png)

In this calibration, 100 pixels span a meter and the feet rest at row 856. Row 277 gives a horizontal cut at 579 cm. Intersect the same viewing ray with the back of the plate and the top of the seat. The separation along that ray is **0.95 mm**. This is a local measurement on the mesh. The drawing alone cannot establish it.

Repeat nearby cuts. Half a pixel lower, the ray passes beyond the seat. Check [the full solids](../../../../docs/inspection.md) for minimum clearance and enclosed pockets. Then test [joint movement](../../../../docs/mechanics.md), [weight transfer](../../../../docs/contact.md) and [the exported geometry](../../../../docs/unreal.md).

For another assembly, keep the method and determine its own dimensions and tolerances. The reference images illustrate the procedure. The example mesh is separate from the toolkit.
