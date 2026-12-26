**English** · [日本語](ja/vision-methods.md)

# What counts as a surface?

[Run the lab](vision-study.md) · [Record a study](vision-record.md) · [Capture contract](vision.md)

A white stripe across a hood can be paint, a reflection, an opening or a crease. The decision matters. Turning every line into an edge would cut up the hood. Keeping the hood in one piece may erase a real step. Evaluate both errors on entire assemblies and on parts at a known scale.

## Ground truth and its limits

| Evidence | Decision in ForgeMesh | Constraint |
|---|---|---|
| [ABC](https://arxiv.org/abs/1812.06216) and [Omnidata](https://openaccess.thecvf.com/content/ICCV2021/papers/Eftekhar_Omnidata_A_Scalable_Pipeline_for_Making_Multi-Task_Mid-Level_Vision_Datasets_ICCV_2021_paper.pdf) | Derive geometric targets from controlled models at the RGB camera. | We have triangulated visible surfaces. Analytic CAD faces and hidden geometry are unavailable. |
| [RINDNet](https://arxiv.org/abs/2108.00616) | Separate geometry labels from lighting and reflectance. Test a clean and a painted render with the same geometry and seed. | A cut in color alone has no geometry label. We do not classify the cause of every edge. |
| [Domain randomization](https://arxiv.org/abs/1703.06907) | Vary cameras, lighting, exposure and noise. Reuse labels for relighting at a fixed camera. | Evidence on synthetic images cannot establish photographic accuracy. |
| [PlaneRCNN](https://arxiv.org/abs/1812.04072) | Distinguish a visible patch from a fitted 3D plane. | Our output is an image partition. Curved strips may stay connected. |

Only RGB and a foreground mask enter prediction. The supplied mask removes the task of detecting a silhouette. Measure that dependency separately before using automated masks. The [capture rules](vision.md) connect shared edges with a local 12° tolerance and split disconnected visible support. Inspect small bevels, coincident edges, curvature and thin parts. A coarser camera can replace a large fraction of the reference with one-pixel patches.

## Models and fixed budget

The seven input channels contain foreground RGB centered at 0.7, a local residual against a masked 7 × 7 mean scaled by 10, and the mask. A small five-convolution baseline is compared with a three-scale encoder and decoder with skips inspired by [U-Net](https://arxiv.org/abs/1505.04597). The primary loss is foreground binary cross entropy with positive weight 2, averaged per image. The [implementation](../vision/train.py) also randomizes brightness, contrast and noise.

| Name suffix | Plate draws | Fixture draws | Machine draws | Use |
|---|---:|---:|---:|---|
| plates | 24 | 0 | 0 | Reference distribution |
| fixtures | 12 | 12 | 0 | Added geometric variety |
| mix | 12 | 6 | 6 | Substitute machine images at fixed draw count |
| geometry | 12 | 6 | 6 | Add 0.12 × normal cosine error and 0.10 × absolute relative depth error on non-plate draws |

Choose from tiny-{plates, mix}, context-{plates, fixtures, mix, geometry} and links-{plates, fixtures, mix}. Sampling uses replacement. Equal updates do not equalize the number of unique images. Normal and depth supervision is optional. A boundary score does not validate either auxiliary task.

- Defaults use seeds 17, 42 and 73. AdamW uses weight decay 0.01 and cosine decay from 0.0025 to 0.00015 over 1,200 updates. Validate every 100 updates and at the last step. Select the earliest checkpoint with maximal mean validation F1. Search thresholds 0.20 to 0.90 in steps of 0.05, preferring the lower threshold on ties.
- The [directional variant](../vision/links.py) learns cut probabilities for horizontal and vertical pairs at offsets 1 and 3. Valid pairs add an unweighted binary cross entropy. Only immediate neighbors form the deployment graph. The [affinity graph literature](https://arxiv.org/abs/0911.5372) motivates evaluating the resulting components separately. The training loss here is local.
- [Grouping](../vision/panels.py) uses 17 direct thresholds from 0.10 to 0.90. An extended search adds seven cutoffs from 0.10 to 0.70 at each of three minimum seed fractions (0.003, 0.012, 0.025). Try each with one input and with the average of eight rotations and reflections, restoring directed endpoints. This gives 76 configurations. With seeds, flood only foreground over a four-neighbor grid with link costs between pixels. This is a marker-based adaptation of the [watershed idea](https://pubmed.ncbi.nlm.nih.gov/20299715/). Narrow faces can disappear. No target region count enters grouping.
- Models predicting only boundaries use a separate 20-option marker search. Calibration optimizes validation PQ unless the extended covering mode is selected. The harness metric controls the primary reported comparison. It does not change checkpoint selection. For example, choosing BF1 leaves checkpoint selection on exact F1.

## Read the scores together

A foreground transition marks both pixels on a horizontal or vertical link. Outer silhouettes never count. All regions enter scoring, including slivers. Each image has one reference partition. [Metric implementation](../vision/measure.py)

| Measure | Definition per view | Failure to watch |
|---|---|---|
| F1 | Twice the number of exact boundary hits divided by the sum of reference and predicted boundary counts. Two empty sets score 1, one empty set scores 0. | On crowded machines even marking all foreground can score well. Include that baseline. |
| BF1 | Same formula with maximum one-to-one matches in a 3 × 3 window. Inspired by [Martin et al.](https://www.cs.princeton.edu/courses/archive/spr04/cos429/papers/martin_et_al.pdf). We maximize cardinality with unit capacities. | A one-pixel tolerance can hide a shifted edge. This differs from the Berkeley benchmark. |
| PQ and RQ | For predicted set P and reference set G, pair only IoU > 0.5. PQ = 2 × sum of matched IoUs / (count P + count G). RQ replaces that sum by the number of pairs. Class-free adaptation of [panoptic quality](https://arxiv.org/abs/1801.00868). | Tiny regions count equally. Track the fraction of reference regions covering at least 1% of visible area that find a match. |
| Covering | For each reference region take its best IoU across predictions. Weight by its area and divide by total visible area. See [Maire, §3.4.1.4](https://eecs.berkeley.edu/Pubs/TechRpts/2009/EECS-2009-129.pdf#page=58). | Large plates dominate. Also inspect the single-region and one-region-per-pixel baselines. |
| Flat controls | For a known single surface measure the fraction of views split into more than one region, and the mean foreground fraction marked as edge. | Suppressing every boundary wins on flats. Keep a separate test with real folds. |

## Evidence and reproducibility

1. [Leakage](https://arxiv.org/abs/2207.07048) can occur across different exports of one design. Record lineage before a split. Keep whole assemblies, related parts and stress views in their original family. Reserve new designs after any look at test results. The runner checks exact digests and crossing frames, while family decisions need design knowledge.
2. Following the concerns about [variance](https://arxiv.org/abs/2103.03098), pair the same seeds and parents. Compute a view mean within parent, average paired differences over seeds, then weight parents equally. Resample the parent differences 30,000 times with NumPy default_rng(202612) and report the 2.5 and 97.5 percentiles. Report positive parents and leave-one-parent-out extremes. These descriptive limits omit retraining variance. With few families they are fragile. Show all parents, seed dispersion and losses. Treat secondary contrasts as exploratory.
3. [Pineau et al.](https://arxiv.org/abs/2003.12206) and [The ML Test Score](https://research.google/pubs/the-ml-test-score-a-rubric-for-ml-production-readiness-and-technical-debt-reduction/) inform the audit. Test color and label alignment, duplicate rejection, metric edge cases, interruption, notebook parity, frozen selections and export rejection. Record failures with the original evidence.
4. Follow [Jupyter guidance](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1007007) with a fresh kernel, [Colab runtime guidance](https://research.google.com/colaboratory/faq.html) with a local backup and [PyTorch checkpoint guidance](https://docs.pytorch.org/tutorials/beginner/saving_loading_models.html) with optimizer and scheduler state. [Deterministic operations](https://docs.pytorch.org/docs/stable/generated/torch.use_deterministic_algorithms.html) do not guarantee byte equality across platforms. Compare the selected weights and predictions after a restart on the same stack.

These sources motivate design choices. No external benchmark result, training data or pretrained weight is bundled with this lab.
