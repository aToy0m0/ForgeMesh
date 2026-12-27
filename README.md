**English**　/　[日本語](docs/ja/README.md)

![ForgeMesh. A white armored humanoid with a dark blue frame and cyan running lights steps into a two-foot stance.](docs/posed.png)

*Rendered from the articulated 3D model in ForgeMesh. The four views below show the same assembly at rest.*

# ForgeMesh

**Model mechanical assemblies from reference drawings.** Shape each face, test how parts fit and move, and export the result to Unreal Engine. ForgeMesh runs locally.

[Mecha skill](.agents/skills/forgemesh-mecha/SKILL.md)　·　[Build the lamp](#build-the-lamp)　·　[Materials](docs/finishes.md)　·　[Motion](docs/contact.md)　·　[Unreal Engine](docs/unreal.md)　·　[Vision lab](docs/vision-study.md)　·　[All guides](docs/index.md)

## From four views to one model

**Before**　·　AI-generated reference drawing

![Front, left, rear and right views of the white humanoid in the original drawing](.agents/skills/forgemesh-mecha/references/drawing.png)

**After**　·　Four orthographic renders of the same 3D assembly in ForgeMesh

![The saved ForgeMesh model from the same four directions at the same scale](.agents/skills/forgemesh-mecha/references/turnaround.png)

Both sheets use the same view centers, scale and ground line. Compare the head, shoulder width and stance across the front and side views. Check the fit from the back as well.

## Study a mechanical assembly with Astra 6.3

The bundled [ForgeMesh skill](.agents/skills/forgemesh-mecha/SKILL.md) guides the work one face at a time. In the [illustrated example](.agents/skills/forgemesh-mecha/references/white-armor.md), follow five faces across two views and cut through the fitted plate to measure the gap under one corner.

> Compare the whole machine from four directions. Identify where a surface changes direction, where a second part starts and where a marking lies on a single face. Check the fit in section.

**Multi-view reconstruction**　[Capture a turntable](docs/vision-turntable.md), isolate a housing and recover an editable shell. Use five extra views to inspect a recessed lid. Check reprojected contours in OpenCV and planar faces in libigl.

**Fit a shared model**　[Adjust linked parts with Ceres](docs/vision-alignment.md) across fixed views. Check the exported shapes against your masks and landmarks, then review the contacts that changed.

**Build from depth**　[Inspect horizontal and vertical sections](docs/depth-planes.md), fit each plane from its interior points and rotate the shared corners in an offline draft. Export a closed plate while keeping the editable quads.

**Vision lab**　[Train a surface predictor](docs/vision-study.md) on local renders. Compare designs and lighting conditions, check painted flat controls and export a [bilingual study record](docs/vision-record.md) for review. The walkthrough includes an optional [Colab notebook](vision/surface-lab.ipynb).

From the repository root, use the [POSIX script](.agents/skill.sh) to read the skill and measure a highlight in the original drawing. The second command uses the [Python dependencies](requirements.txt).

```sh
sh .agents/skill.sh
sh .agents/skill.sh trace
```

The humanoid is an illustrated study. For a complete build with an editable recipe, try the inspection lamp below.

| Model | Measure | Deliver |
|---|---|---|
| Loft armor through asymmetric sections. Add turned hubs, bent rails, sockets and flush markings. | Reopen the GLB. Locate cavities, detached mounts and overlaps. Compare silhouettes in calibrated views. | Review the assembly in an offline 3D page. Bake a static GLB or export a hierarchy for Unreal Sequencer. |

The C++20 tools generate, edit and render geometry. Python coordinates the build and uses Manifold for solid operations. No Blender installation, hosted model or API key is needed. The toolkit does not infer a complete mesh from a photograph.

## Build the lamp

<div align="center">
  <img src="docs/lamp.png" alt="ForgeMesh inspection lamp with separate head, rotating yoke and base" width="100%">
</div>

Use Windows x64, the **x64 Native Tools Command Prompt** for Visual Studio 2022, RapidJSON 1.1 and Python 3.12. Run these commands in the project root. Replace the include path with the folder containing `rapidjson/document.h`.

```bat
set "RAPIDJSON_INCLUDE=path\to\include"
build.cmd
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
```

For a complete build with both Unreal exports, run the command below and open `workshop/review.html`.

```bat
python project.py workshop --lamp --axes
```

### Run individual stages

Generate the [two-axis fixture](lamp.py) in a new directory. The checks include both ends of every path and 23 intermediate samples.

```bat
python lamp.py demo
python assemble.py demo/lamp.json demo/assembly --checks demo/checks.json --steps 24 --strict
python present.py demo/assembly/model.glb demo/review.html --checks demo/checks.json --steps 24 --axes
```

Open **`demo/review.html`**. Click the orange head, try the positive and negative angle buttons, then isolate the yoke to inspect its pivot hole. Select **Focus** and scrub the motion. The inspector shows the measured gaps in millimeters.

![Four renders of the included lamp, including exploded and tilted views](docs/lamp-views.png)

| Output | What to check |
|---|---|
| `demo/lamp.json` and `demo/checks.json` | Editable section geometry, pivots, gap limits and poses |
| `demo/assembly/model.glb` | Three rigid groups with separate origins |
| `demo/assembly/report.json` | Shell integrity, attachments and any failed samples |
| `demo/assembly/pose_Focus.glb` | A static snapshot of the downward tilt |
| `demo/assembly/preview.png` | A CPU render of the neutral assembly |

If a required check fails, `assemble.py` prints a JSON failure and leaves the requested output directory absent. Choose a fresh destination for each revision. For contact between samples, run the [additional clearance check](docs/mechanics.md#check-between-poses).

## Read the folds in a drawing

![Same geometry under two lights, with signed angles measured across the cover](docs/folds.png)

[Build this cover](docs/parts.md) and turn the light to follow its two ridges and central valley. Keep the original crop coordinates to compare a single visible plate in the assembly. Move two joints together to check the fit.

## Finish a surface and check a moving joint

![Enamel and bronze lamp housings with a frame from the motion test](docs/finishes.png)

```bat
python lamp_study.py study
```

Open **`study/finish.html`** to pick a material on the lamp. Try brushed steel, cast gunmetal or a worn bronze finish. Save the settings for the next build or download a textured GLB.

In **`study/swing/review.html`**, scrub the same mechanism through a two-second swivel. The support plot tracks the mass center, estimated pressure center and slip at the base. The Unreal package keeps a key at each tested frame.

## Use the results

- [Shape surface details](docs/finishes.md) using projected grooves, controlled normal splits and repeatable PBR textures.
- [Test ground contact](docs/contact.md) with fixed feet, moving covers and a timed path.
- [Build a mechanism](docs/mechanics.md) with parented joints, telescoping links and floor contact.
- [Match a drawing](docs/guide.md) with an interactive split view, highlight excess geometry and edit a static GLB.
- [Measure an insertion](docs/joints.md) between selected surfaces.
- [Inspect a joint in section](docs/inspection.md) to locate interference, trapped cavities and detached parts.
- [Import into Unreal](docs/unreal.md) as one static mesh or several movable actors with a Level Sequence.
- [Review the design and tests](docs/design.md) for file limits and assumptions.

Keep your inputs and generated inspection pages private when the source design is private. Each page embeds its geometry.

[Documentation](docs/index.md)　·　[Dependency notice](NOTICE.txt)
