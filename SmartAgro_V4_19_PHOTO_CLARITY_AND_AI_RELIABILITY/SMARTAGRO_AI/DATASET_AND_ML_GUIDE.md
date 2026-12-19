# SmartAgro crop ML: dataset, training and validation

## Current status

The repository does **not** bundle a labelled crop dataset or a trained crop model. The application therefore uses its transparent agronomic fallback unless a model artifact is installed. Never describe the fallback as machine learning.

## Candidate public benchmark dataset

A candidate for a first benchmark experiment is Kaggle's **Smart Farming Data 2024 (SF24)**, dataset slug `datasetengineer/smart-farming-data-2024-sf24`, version 1. Its Kaggle listing identifies a CC0: Public Domain license and a file named `Crop_recommendationV2.csv` with N, P, K, temperature, humidity, pH, rainfall and crop label fields, plus additional fields. See:

- https://www.kaggle.com/datasets/datasetengineer/smart-farming-data-2024-sf24/versions/1

Before use, open the dataset's current Kaggle page, verify the license and version, inspect its original collection/source notes, and retain the downloaded version and SHA-256. A public-domain license does not establish that rows are field-measured, representative of Karnataka, or suitable for production agronomy. Treat this as a **benchmark dataset**, not local ground truth.

Download using the Kaggle CLI after configuring your own Kaggle credentials:

```bash
pip install kaggle
kaggle datasets download -d datasetengineer/smart-farming-data-2024-sf24 -p data/raw/sf24 --unzip
```

Confirm that `Crop_recommendationV2.csv` contains the required columns: `N`, `P`, `K`, `temperature`, `humidity`, `ph`, `rainfall`, and `label` (or rename those columns to `n`, `p`, `k`, `temp`, `humidity`, `ph`, `rainfall`, `crop`). Do not invent or synthesize labels to fill missing columns. Units and measurement definitions must be checked against the dataset documentation.

## Train and evaluate

From the `SMARTAGRO_AI` directory:

```bash
python -m pip install -r requirements.txt
python scripts/train_crop_model.py data/raw/sf24/Crop_recommendationV2.csv \
  --source "Kaggle: datasetengineer/smart-farming-data-2024-sf24, version 1" \
  --license "CC0 (verify current Kaggle version terms before redistribution)" \
  --region "Dataset region not independently established"
```

The trainer:

- validates required fields and plausible broad value ranges;
- removes exact duplicate feature/label rows and reports invalid rows;
- compares Random Forest and Extra Trees using stratified cross-validation;
- evaluates the selected model on a held-out test split;
- records accuracy, balanced accuracy, macro-F1, per-class metrics, confusion matrix, class counts, data SHA-256, source and license;
- rejects the artifact if holdout macro-F1 is below the configured threshold;
- marks any resulting model `benchmark_only`.

If the CSV contains a meaningful farm/site/district identifier, use `--group-column site_id` (replace with the actual column) so the holdout separates groups. If each class is not represented in both splits, the trainer stops rather than reporting misleading metrics.

## Application behavior

The model is only considered when an artifact has the expected seven-feature schema, source, license, evaluation metrics and an explicit activation status. ML inference abstains unless all seven required measured inputs are present. Missing pH/NPK are **not** imputed for farmer-facing ML predictions; the transparent agronomic fallback continues to work with partial inputs.

A benchmark model's class confidence means similarity to labels in that dataset. It is **not** the probability that a crop will thrive, yield well, or be profitable on a particular farm. The app combines the ML signal as a small component of its nine-engine ranking while retaining independently visible agronomic evidence and confidence/coverage reporting.

## Required before regional production activation

1. Obtain field-level observations from agricultural universities, KVKs, research stations or documented farm trials, with consent and data-use rights.
2. Record district, season, sowing date, crop variety, soil-test method and units, weather period, irrigation, management and outcome labels.
3. Keep farms/seasons/districts separated between training and final evaluation to prevent leakage.
4. Evaluate macro-F1, balanced accuracy, per-class recall, calibration and out-of-domain behavior; compare against agronomist baselines.
5. Have Karnataka/local agricultural experts review recommendations and failure cases.
6. Only then mark a model `regionally_validated` through a reviewed model-release process. Do not manually change metadata just to force activation.

## Other model contracts

- Disease image model: expert-labelled regional images, farm/source-grouped holdout, per-class recall and abstention required.
- Yield model: local multi-season records; validate by district/season and report prediction intervals.
- Neither model is included or claimed trained by this crop-classifier milestone.
