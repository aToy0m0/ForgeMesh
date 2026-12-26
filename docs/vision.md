[English](vision.md) · [日本語](ja/vision.md)

# Capture visible surfaces

Build the current renderer with the [standard build](../README.md). Install NumPy, Pillow, SciPy and scikit-image in your Python environment. Use a static ForgeMesh GLB you are allowed to process. From the repository root run

```console
python test_capture.py
python vision/test_surfaces.py
python vision/capture.py part.glb views.npz --views 32 --seed 17
```

The destination must be new. Repeat `--node NAME` to include selected nodes. The file contains **RGB**, **visible face regions**, **geometric normals** and **relative depth** for identical cameras. Inspect the arrays with `numpy.load("views.npz", allow_pickle=False)`.

| Field | Shape per view | Meaning |
|---|---|---|
| rgb | 88 × 88 × 3 | Display RGB, uint8 |
| faces | 88 × 88 | Zero background. Positive IDs are 4-connected visible patches within each image. |
| normals | 88 × 88 × 3 | Signed int8, divide by 127. Right, up, toward camera. |
| depth | 88 × 88 | Float16, closest foreground at 1 and farthest at 0. Constant depth maps to 0. Use faces for the mask. |

The archive also stores `parent`, a 32-byte SHA-256 digest of the complete input GLB. Selecting different nodes from that file retains the same parent. Use `--smooth` to render color separately with 2 × 2 subpixels and six rays. Geometry labels stay at the pixel center. On thin edges the averaged RGB can differ from the color of the center surface.

Continue to the [Vision lab](vision-study.md) for grouped splits and training, or see [methods and sources](vision-methods.md).

## How the labels work

`Scene.render(capture=True, aa=1)` returns an image and a dictionary with the triangle index (−1 for background), signed depth relative to the camera center in meters, world-space geometric normals, camera axes, scale and center. Labels come from the depth-tested fragment before lighting and texture normals. Existing calls still return a single image. A simulated floor shadow carries no geometry label.

A triangle index is an address into the scene. Using it as a surface label would draw diagonals across flat parts. The exporter groups triangles across shared manifold edges with local normal changes up to 12°. Endpoints use a one-micrometer quantization grid. This local rule can merge a smoothly curved strip, and a fractured edge can split a visually continuous plane. The labels describe visible patches, without a guarantee of planarity or semantic part identity. Paint alone contributes no label. Use a different split for each parent design, including its mirrored parts and all its views.

The output contains renders of your assets. Keep the archive and all raw experiments outside version control.
