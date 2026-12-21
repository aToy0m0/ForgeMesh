**English**　/　[日本語](ja/inspection.md)

# Inspect a mechanical joint

[Build the lamp](../README.md)　/　[Assembly checks](mechanics.md)　/　[Index](index.md)

The outside of a model can look convincing even when a pin goes through solid material or a cut leaves a sealed pocket. These four sections come from the same inspection lamp. The orange yoke should turn around the teal pin.

![The working joint, a narrow socket, an internal pocket and a displaced yoke](sections.png)

The image shows a cut at Y = 0. Gap and volume readings come from the complete 3D meshes. The three faulty variants all failed the strict build.

| Case | What changed | What to inspect |
|---|---|---|
| Correct fit | The socket radius is 3.08 cm around a 3 cm pin. | `attachments` reports a 0.798 mm minimum gap on the triangulated parts, inside the 0.35–1.2 mm band. |
| Interference | The socket radius shrank to 2.65 cm. | The red area is 157.90 mm² on this plane. `overlaps_mm3` reports about 13,969 mm³ throughout the joint. Inspect `overlap_bounds` before resizing the socket. |
| Sealed cavity | A 3.6 × 1.8 × 1.4 cm cutter stayed inside the base. | `enclosed_voids` reports about 9,072 mm³. Remove the unintended cutter or extend it to the exterior if an opening was intended. |
| Detached yoke | The yoke and head moved up 3.4 cm together. | The gap grew to 11.442 mm. `mounts.unmounted` lists both parts because the chain to the base broke. Restore the mounting position and recheck the motion. |

## Cut through a saved GLB

Run these commands in the tool folder. Skip the first command if `workshop` already contains the example.

```bat
python project.py workshop --lamp --axes
python slice_mesh.py workshop/assembly/model.glb seat.svg --axis y --at 0 --groups Base Yoke --bounds -10 -0.2 10 10
python slice_mesh.py workshop/assembly/pose_Focus.glb tilt.svg --axis x --at 0
```

- The plane position and optional crop are in author-space centimeters. The display axes are YZ for X cuts, XZ for Y cuts and XY for Z cuts. The crop gives the lower left and upper right corners in that order.
- Open the SVG and zoom in. Each visible group has a color recorded in the JSON. The last paths mark shared areas in red. Holes stay open. Use the grouped GLB to retain the part names.
- The command reports the section areas in mm² inside the crop. `ok` means the measurement completed. Check `overlaps` for any shared area. A plane outside all selected solids or a file that already exists produces an error.
- A cut coincident with a flat face can change abruptly. Shift the plane slightly in both directions and compare. A white region in one cut might be a through-hole. Check the complete solid before deciding it is a sealed cavity.

## Diagnose other failures

```bat
python diagnose.py workshop/SM_Lamp.glb
```

| Symptom | First checks |
|---|---|
| A seam opens, a face flickers or a part looks inside out | Inspect `problem_edges`, `duplicate_faces`, `opposed_faces` and `invalid_normals`. The diagnostic welds equal positions across material and normal seams. |
| Two solids touch only at a corner | At a healthy vertex, neighboring triangles form one continuous fan. `pinched_vertices` counts multiple closed fans at a vertex even when every edge has a mate. `vertex_samples` gives up to eight locations in cm. Bad edge endpoints are reported with the edges. |
| A feature disappears | Inspect `no_surviving_faces`, then check operation order and cutter depth. Check `thin_triangles` for small triangle altitudes after export. This value does not measure wall thickness. |
| A texture or highlight stretches | Check `collapsed_uv` and `invalid_tangents` on the baked mesh. Check UV scale and seams visually as well. |
| Parts collide only while moving | Rebuild with `--clearance 0.05` and inspect [the intervals between poses](mechanics.md#check-between-poses). |

The checks evaluate the specified geometry, motion and constraints. Visually check intentional clearances, material choices and the scale after [importing into Unreal](unreal.md).
