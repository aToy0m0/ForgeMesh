**English** · [日本語](ja/vision-record.md)

# Surface study record

[Lab guide](vision-study.md) · [Methods and sources](vision-methods.md)

Copy the table into a private research directory. Write the first six rows before fitting. Give this plan a local version and keep subsequent changes as amendments. A private timestamp is useful for an audit. It does not constitute independent registration.

## One record per comparison

| Section | Fill in |
|---|---|
| 01 · Question | Which machines and conditions are in scope? What decision will the comparison change? |
| 02 · Hypothesis | Which change should improve which metric? Name the baseline, signed contrast, minimum useful gain and acceptable losses. |
| 03 · Origin and rights | Who controls the source material? May it be processed locally, sent for training or redistributed? Keep these decisions separate. |
| 04 · Split | List parents, variants, related parts, capture seeds, render settings and view counts by role. Note prior exposure and near duplicates. Reserve new designs. |
| 05 · Budget | Record architecture, batch composition, optimizer, updates, seeds, calibration grid, tie rules and stop or retry policy. |
| 06 · Outcomes | Declare one primary outcome. Specify how views and parents are weighted, stress tests, flat controls and checks for lost folds. Plan exclusions and missing values. |
| 07 · Execution | Record local Git revision, exact versions, commands, checked files, timestamps, warnings, interruptions and amendments with reasons. |
| 08 · Results | Include all conditions, individual design means, seed variation, paired effects, uncertainty, failed runs and negative outcomes. Separate previously seen designs. |
| 09 · Interpretation | Which claims survived the controls? Where did a metric reward a poor result? Which retests are exploratory? What should stay unchanged? |
| 10 · Distribution | Document approved material, remaining restrictions, reproducible subset, limitations, reviewer and exact destination privately. |

Use [Datasheets for Datasets](https://arxiv.org/abs/1803.09010) for provenance and the [Model Cards](https://arxiv.org/abs/1810.03993) approach for intended use, disaggregated results and limitations. Keep the local record separate from the text intended for readers.

## Where to find the evidence

| Stage | Local files and contents |
|---|---|
| prepare | `plan.json` stores the training and test fingerprints, source fingerprints and schedule. `events.jsonl` starts with the plan digest and records milestones in JST (UTC+09:00). |
| fit | Each member has `curve.json`, `run.json` and `weights.pt`. A local training run also keeps `latest.pt`. Imported runs keep their checkpoint in the original notebook ZIP. |
| freeze | `models/` contains deployment copies and calibration settings. `frozen.json` pins the model manifests before scoring. |
| score | `evaluation/` contains per-view measures and `scores.json`. Use the local per-view files to investigate failures. |
| review | A separate destination receives a numeric summary, English and Japanese Markdown, checksums and a ZIP. No network transfer occurs. |

A study directory excludes its contents from Git by default. Keep a private journal and its own Git history outside this folder. Record changes to the protocol before starting another run. Avoid copying data, credentials or large checkpoints into Git.

## From evidence to a draft

```console
python vision/harness.py review study review-copy
python vision/report.py review-copy/scores.json second-review
```

Start from a scored run. The first command checks the recorded aggregate fingerprint. The second regenerates the reader files from the typed summary. It cannot verify the original measurements. New destination directories are required. The [exporter](../vision/report.py) accepts predefined condition names and bounded numeric fields. It rejects extra keys, free-form labels, duplicate JSON keys, nonfinite numbers and mismatched shapes.

- [ ] Open **README.md**, **ja.md** and **scores.json** inside the ZIP. Verify the three hashes in **SHA256SUMS**. Compare against the private run.
- [ ] Check the ordering of each score row. Fields are F1, BF1, PQ, RQ and optionally Covering. Separate runs have one block per seed. An ensemble has one block. Each block contains one row per parent in input order.
- [ ] Summarize the question, method, controls, failures and limitations in fresh wording. Explain what a reader can reproduce when the source material is restricted.
- [ ] Check whether even anonymous group sizes or scores reveal sensitive facts. Review all files and their metadata. Do not include local paths, account details, original images, model files, weights, console output or runtime inventory.
- [ ] Check the permitted destination and scope before sharing. Neither command publishes a report. Keep the complete original evidence private.
