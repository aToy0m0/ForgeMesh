[English](vision-study.md) · [日本語](ja/vision-study.md)

# From rendered surfaces to a reproducible comparison

**Question**　Can a masked RGB image reveal which parts of a machine belong to the same visible surface? Test that question against geometry you control. Keep learning, calibration and evaluation separate. The outputs are internal boundary probabilities and a region map. The predictor does not estimate physical depth or a rig. For a calibrated series of views, the [housing fitter](vision-turntable.md) can use directional edge predictions to build a mesh.

[Capture format](vision.md)　·　[Notebook](../vision/surface-lab.ipynb)　·　[Study record](vision-record.md)　·　[Methods and sources](vision-methods.md)

![Model and fixture images are split by design. Only training and validation can go to Colab. Test scoring follows a frozen selection, then a local aggregate export.](vision-lab.png)

[Editable workflow](vision-lab.drawio)

## 1 · Run the entire path without private assets

Use the [Windows build](../README.md) first. Run in the repository root with Python 3.12. Install the base requirements and a compatible [PyTorch build](https://pytorch.org/get-started/locally/). CPU is sufficient for these examples. For a CPU-capable installation, use the following commands.

```console
python -m pip install -r requirements.txt
python -m pip install "scipy>=1.15,<2" "scikit-image>=0.25,<1" "torch>=2.6,<3"
python test_capture.py
python vision/test_coupons.py
python vision/test_harness.py
```

Use fresh output names. The demonstration substitutes a generated cap for the machine slot. It tests file and execution contracts. Six optimizer steps cannot estimate recognition quality.

```console
python vision/coupons.py sample-flat --profile flat --sides 4 --seed 11 --views 4
python vision/coupons.py sample-fold --profile peak --sides 5 --seed 12 --views 4
python vision/coupons.py sample-source --profile cap --sides 6 --seed 13 --views 4
python vision/coupons.py sample-val --profile peak --sides 7 --seed 14 --views 4 --paint none
python vision/coupons.py sample-a --profile cap --sides 8 --seed 15 --views 4 --paint double
python vision/coupons.py sample-b --profile flat --sides 9 --seed 16 --views 4 --paint dashed
python vision/harness.py prepare comparison --scope smoke --metric covering --arms links-fixtures links-mix --seeds 17 42 --steps 6 --interval 3 --plates sample-flat/views.npz --fixtures sample-fold/views.npz --machines sample-source/views.npz --validation sample-val/views.npz --test sample-a/views.npz sample-b/views.npz
python vision/harness.py fit comparison --device cpu
python vision/harness.py score comparison
python vision/harness.py review comparison review
python vision/report.py review/scores.json second-review
```

Open **review/README.md** or **review/ja.md**. The second export should have the same ZIP digest on the same stack. The six shapes, 24 images and two seeds are small enough for a quick check. Each ZIP includes the score matrix and both languages. No service receives the archive.

## 2 · Design a real study

Write the [study record](vision-record.md) before training. Start with whole assemblies. Assign related parts, mirrors, cameras, poses and revisions to the same split. Count related parts as one parent design in uncertainty estimates. Acquire permission before using other people's work.

1. Render one archive per parent or node subset with [capture.py](vision.md). Use `--smooth` for a four-sample color pass while retaining center-sampled geometry. Preserve the complete GLB digest, family assignments, argument list, units and view plan privately.
2. Replace the six example inputs with plates, fixtures, separate machines, calibration designs and at least two independent test designs. Hold out more when possible. A different GLB hash does not establish design independence. A node selection retains its source GLB identity. Different captures of the same test GLB share a group. For correlated exports, choose one representative GLB per family or aggregate externally before drawing conclusions.
3. Compare matched recipes. This example tests the substitution of machine views for half of the fixture slots. The default budget is 1,200 updates per run with validation every 100 updates.

```console
python vision/harness.py prepare study --arms links-fixtures links-mix --metric covering --seeds 17 42 73 --plates plates.npz --fixtures fixtures.npz --machines machines.npz --validation validation.npz --test design-a.npz design-b.npz design-c.npz
python vision/harness.py fit study
python vision/harness.py score study
python vision/harness.py review study review-copy
```

The first arm is the comparison baseline. The runner uses the same seeds and update count. `--metric` is the reported primary contrast. Covering additionally selects the area objective for directional models. For the isolated grouping search use `--scope isolated --metric pq` with dedicated validation images. Both extended modes require links models. Use `--device cpu` or `--device cuda` with `fit` to force a device.

**Failure and recovery.** A restart of `fit` checks the frozen plan, source and training archive, skips verified completed runs and restores interrupted runs with a complete checkpoint. A run interrupted before its first checkpoint may have a folder without usable weights. Preserve the failed folder outside the study root and rerun that fit. A changed plan, altered selection or new test requires a fresh directory. If scoring fails, keep the test-opened event, document the error and retry the same frozen selection. A completed evaluation cannot be overwritten by the runner. Keep the original record and describe any retry. Local checksums catch accidental changes. Anyone who can edit both data and logs can also rewrite the checksums.

## 3 · Train one member in Colab or a local notebook

Open [surface-lab.ipynb](../vision/surface-lab.ipynb) in Jupyter or upload the notebook to [Google Colab](https://colab.research.google.com/). Start a fresh runtime and run all cells in order. The notebook writes the same training modules as the CLI and requires PyTorch, NumPy, SciPy, scikit-image and Pillow. It does not install packages, mount Drive or fetch weights.

| Mode | Inputs and result |
|---|---|
| `example` | Four updates on generated arrays. No upload and no useful model claim. |
| `local` | Place a copy named `training.npz` in the current notebook directory. Saves `experiment.zip` there. Use a fresh directory for every member. |
| `upload` | Upload only the training archive when prompted. Download the private ZIP before deleting the runtime. |

**Data boundary**　The training file includes images, geometry targets and validation examples. Only use upload mode if those contents can leave your device. Keep `held-out.npz`, source assets, reference drawings, credentials and logs local. Only load checkpoints you created and trust.

- Match ARM, SEED, STEPS and INTERVAL with the plan. Set EXPECTED_SHA256 from its training digest. For the assembly example choose COVERING. Use ISOLATED for the separate isolated-parts search. Leave both off for the default direct graph.
- To interrupt a 1,200-step run deliberately set STOP to 500 with INTERVAL 100 and run through the export cell. Save the ZIP. To resume in a fresh runtime set RESUME to True and STOP to 0. Supply the same training file and trusted `latest.pt`. In local mode both files belong next to the notebook. Save to a new directory. Automatic checkpoints on a temporary disk cannot recover a lost VM.
- To import a completed notebook member run `python vision/harness.py receive study experiment.zip` before `fit`. Repeat for other completed members with distinct ZIPs. The runner takes three fixed files and verifies the training configuration and weights. The next fit recalibrates locally. It never executes code from the ZIP. Run `fit` to complete or verify all members and freeze them, then `score` and `review`.
- Check the ZIP before ending the runtime. If a GPU was allocated, release it after saving. Clear cell outputs before sharing a notebook. Colab resources and runtime lifetimes vary. See the [Colab FAQ](https://research.google.com/colaboratory/faq.html) and [file I/O guide](https://colab.research.google.com/notebooks/io.ipynb).

## 4 · Apply a frozen model

```console
python vision/infer.py study/models/links-mix-17 crop.png prediction
python vision/bundle.py calibrate study/training.npz ensemble study/links-mix-17 study/links-mix-42 study/links-mix-73 --covering
python vision/infer.py ensemble crop.png ensemble-prediction
```

Use a transparent crop with foreground alpha above zero. An opaque file treats the entire frame as foreground. Preserve aspect ratio and note the input scale. `confidence.npy` stores unthresholded edge probabilities, `edges.png` contains the binary prediction and `regions.png` contains unsigned 16-bit IDs with background zero. Colors in a depth preview have no role in this estimator.

A deployed ensemble averages probabilities before calibration. A table of independent seeds first evaluates each seed and then averages its scores. Label these two procedures separately. Inspect complete machines, multiple parts, large flat panels, narrow rims and new designs before editing geometry.
