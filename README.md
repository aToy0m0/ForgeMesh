**English** · [日本語](docs/ja/README.md)

<div align="center">

# ForgeMesh

**Shape a part. Measure the silhouette. Check the joint.**

`C++20`　·　`Python`　·　`Windows x64`　·　`glTF 2.0`

[Quick start](#quick-start)　 /　 [Modeling](docs/guide.md)　 /　 [Joint clearance](docs/joints.md)　 /　 [Design](docs/design.md)

<img src="docs/pipeline.png" width="880" alt="JSON and GLB inputs flow through modeling, silhouette measurement and export">

</div>

ForgeMesh gives artists and AI agents a local workflow for hard-surface models. Describe cross sections in JSON, edit named parts in a static GLB, and compare the result with calibrated orthographic masks. For an articulated assembly, sample a hinge or slide and find the parts that come too close.

<table>
<tr>
<td width="54%"><img src="docs/probe.png" alt="Four rendered views of the bundled probe"></td>
<td>

### PROBE / 01

Built from the included [model definition](probe.json).

| Metric | Value |
|---|---:|
| Parts | 18 |
| Materials | 4 |
| Triangles | 4,608 |
| Height | 66 cm |

Try changing the last ring of the cyan sensor and rebuilding the model.

</td>
</tr>
</table>

## Quick start

Open the **x64 Native Tools Command Prompt** for Visual Studio 2022. Set the include path to the directory containing the RapidJSON 1.1 headers under `rapidjson/`. For editing and previews, use Python 3.12 with NumPy and Pillow.

```bat
set "RAPIDJSON_INCLUDE=path\to\include"
build.cmd
python -m pip install numpy pillow
forge.exe probe.json probe.glb
python preview.py probe.glb
```

Open the generated PNG or import the GLB through the Unreal Engine Content Browser. Generation runs locally without an editor or an AI service.

## Tools

| Task | Command |
|---|---|
| Validate a loft | `forge.exe probe.json` |
| List mesh names and bounds | `python mesh.py probe.glb` |
| Edit named parts | `python mesh.py probe.glb edits.json result.glb` |
| Measure silhouette errors | `python compare.py result.glb views.json diff.png` |
| Estimate width and depth | `python fit.py result.glb views.json fitted.glb` |
| Check an assembly | `python joints.py assembly.glb joints.json` |

**Scope**　Use static triangle meshes. Reference matching requires binary masks and camera calibration. Rigging, animation and automatic reconstruction from photographs are outside the current scope.

[Documentation](docs/index.md)　·　[Third-party notice](NOTICE.txt)
