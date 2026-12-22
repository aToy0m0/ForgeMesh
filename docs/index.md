**English**　/　[日本語](ja/index.md)

# ForgeMesh documentation

[Build the inspection lamp](../README.md) and follow a part from a cross section to an actor in the editor.

| Task | Guide |
|---|---|
| Map individual faces in front and profile views, then inspect the joint | [Astra 6.3 mecha skill and illustrated example](../.agents/skills/forgemesh-mecha/references/white-armor.md) |
| Identify ridges and valleys, then compare a mounted plate | [Folded plates and visible surfaces](parts.md) |
| Cut a curved seam or edit a material in 3D | [Armor surfaces and metal finishes](finishes.md) |
| Measure weight transfer and foot drift | [Contact, weight transfer and motion](contact.md) |
| Shape an assembly and measure motion | [Mechanical assemblies](mechanics.md) |
| Edit an existing GLB or compare a reference | [Modeling and comparison](guide.md) |
| Check the path of an individual insertion | [Joint clearance and mounting](joints.md) |
| Locate overlaps, enclosed cavities or floating parts | [Measured sections and common failures](inspection.md) |
| Choose between a static mesh and a moving rig | [Unreal Engine](unreal.md) |
| Understand the file limits or run the tests | [Design and verification](design.md) |

![From an editable source through inspection to export](pipeline.png)

[Editable diagram](pipeline.drawio)　·　[Dependency notice](../NOTICE.txt)

## Assembly history

Each assembly in `assemble.py` or `project.py` gets a separate folder in `history/` beside the requested output. Choose a fresh output name per run. Folder names include the Japan local time and a unique suffix.

- `log.json` records start and end times in JST (+09:00), the assembly status and the SHA-256 of any generated GLB.
- `recipe.json` and `checks.json` capture the inputs. Each snapshot retains `model.glb` once generated and `report.json` once checks finish. Use rejected models for diagnosis only.
- A passing assembly does not certify subsequent Unreal exports. Argument errors before assembly and direct calls to `forge.exe` are outside this history.

Keep history local and out of release packages. It can include private designs and error messages. Monitor free space as snapshots are never pruned automatically.
