**English**　/　[日本語](ja/contact.md)

# Contact, weight transfer and motion

[Index](index.md)　/　[Joint limits](mechanics.md)　/　[Unreal Engine](unreal.md)

Start with the [lamp study](finishes.md). Its swivel is small enough to inspect every key. Run each command once with a new output path.

```bat
python balance.py study/assembly/model.glb study/stand.json
python clip.py study/assembly/model.glb study/stand.json study/motion.json replay --name Swing
python studio.py replay/rig center.png --pose Swing --step 24 --ground
```

Open `replay/review.html` and scrub to sample 24. The fixed base should stay planted while the head tilts. The support plot is a top view with forward X pointing up. The dot is the projected mass center. The square is the estimated pressure center. A positive margin puts the point inside the support polygon.

## Choose a contact model

- In the check file, list the support groups in `ground`. The assembly must have a single root. The floor follows the original rest height. All other groups must stay above it.
- Use closed, consistently oriented solids. The center of each solid comes from integrating its enclosed volume. The default weights assume uniform density. To override them, pass `--masses mass.json` to either command with one positive mass in kilograms per group. For the lamp a hypothetical set is `{"Base":4,"Yoke":1,"Head":2}`. Each mass still acts at its geometric centroid.
- Add `"followers":{"Cover":{"source":"Pivot","axis":[0,1,0],"ratio":0.5}}` for a separately modeled cover driven by a hinge named `Pivot`. When the hinge turns 30 degrees, the cover turns 15 degrees in its own parent frame. Declare the driving hinge in `limits`. Leave the follower out of `limits` and frame commands. A follower also inherits its parent transform.
- The contact threshold defaults to 0.1 mm. Only vertices close enough to the lowest point contribute to the convex hull. A support point or a line has no positive area. Treat a zero margin as a warning.

## Author a path

The animation input has one integer `fps` from 1 to 120 and at least three entries in `frames`. Each frame supplies complete pose commands relative to rest. A missing command restores that joint to rest. An optional `offset_xy_cm` moves the whole assembly horizontally in the design frame after joint placement. A short, stationary example follows.

```json
{
  "fps": 24,
  "frames": [
    {"ops": {}, "offset_xy_cm": [0,0]},
    {"ops": {"Head": {"axis": [0,1,0], "angle": 0.01}}},
    {"ops": {}}
  ]
}
```

For walking, keep a support foot fixed in world space. Shift the mass center toward that foot before the other foot lifts. Set the swing target and solve for hip, knee and ankle angles. Include time for double support. Check the motion again after changing armor, mass or duration. The tool measures the path you supply. The joint solution is a design input.

| File | Read it for |
|---|---|
| `report.json` | Frame rate, elapsed time between first and last key, minimum margins and peak slip |
| `balance.json` | Contact vertices as hulls, floor adjustment, mass center, pressure estimate and horizontal drift per frame |
| `motion.glb` | The bind meshes with one glTF animation. Play it in a viewer that supports node animation. |
| `review.html` | Offline playback, contact chart, per-part isolation and sections |
| `rig/rig.json` | Checked actor keys and original rate for `make_sequence`. Pass the enclosing `rig` directory to `import_rigid`. |

`motion.glb` stores one local translation or quaternion rotation track per changed property. The keys use seconds and LINEAR interpolation. A stationary hold keeps its duration with a constant root track. Keep the original assembly and clip JSON for editing. Foot contacts, joint limits and test results stay in the accompanying files. For Unreal Sequencer, use the separate `rig` directory.

The drift check records the initial contact vertices when a foot lands and follows those same vertices until lift-off. Default tolerance is 0.5 mm. A rolling foot may exceed this planted-foot limit. The pressure estimate uses centered finite differences and the point-mass expression `c_xy - c_z * a_xy / (g + a_z)` in centimeters. The endpoints have no acceleration estimate. Nonpositive effective gravity at an interior sample fails the check.

Any failed contact, pressure, slip, overlap or mount check blocks the new output folder. Read the reported sample indices or the input error. Inspect a single path with [continuous clearance checks](mechanics.md#check-between-poses) where appropriate. A timed clip checks its supplied samples. It assumes a level floor, ignores angular momentum and cannot certify friction, actuator force, intermediate collisions or physical stability.
