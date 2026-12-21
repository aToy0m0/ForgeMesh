**English** · [日本語](ja/joints.md)

# Check a hinge or a slide

[Index](index.md) / [Modeling guide](guide.md)

Use a static assembly with separate, uniquely named mesh nodes. List them with `python mesh.py assembly.glb`. The bundled probe is a single merged mesh. Replace the example names and coordinates with your own. Save as joints.json and run `python joints.py assembly.glb joints.json`.

```json
{
  "elbow": {
    "motion": "hinge",
    "moving": ["Forearm"],
    "mount": "UpperArm",
    "obstacles": ["Chest", "Guard"],
    "pivot": [0.3, 1.1, 0],
    "axis": [0, 0, 1],
    "samples": [-15, 0, 15, 30, 45],
    "min_gap": 0.005,
    "max_mount_gap": 0.003
  }
}
```

- Use world coordinates after all parent transforms. A hinge rotates by degrees using the right-hand rule. A slide translates by signed world units along the normalized axis. To check insertion, sample offsets along the assembly path including the seated position.
- The moving group includes descendants. The first moving node supplies the surface measured against the fixed mount. Only the named mesh of each obstacle or mount is tested. List additional stationary meshes explicitly.
- Each sample reports the nearest surface distance to each obstacle. The blocked list contains values below min_gap. A false mount_near means the first moving part is farther from the mount than max_mount_gap. The example assumes meters and illustrative thresholds of 5 and 3 mm.

A zero distance can mean contact or crossing. A small gap cannot prove alignment, a secure fit or adequate strength. Full containment without surface crossing can go undetected. Unsampled motion and unlisted parts are unchecked. Use finer steps near contact and inspect the geometry.

To check containment, overlap, cavities and separation in a complete assembly, see [mechanical assemblies](mechanics.md).
