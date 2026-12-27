# Optional SmartAgro model artifacts

No trained weights or labelled datasets are bundled in this repository.

## Crop recommender

Train with `scripts/train_crop_model.py` using a provenance-documented CSV. The expected feature order is `ph,n,p,k,rainfall,temp,humidity`; target column is `crop`. The trainer compares Random Forest and Extra Trees, evaluates a held-out split, and saves evaluation metadata and the dataset SHA-256. See `DATASET_AND_ML_GUIDE.md`.

The generated model is marked `benchmark_only`. It is a classifier for labels in its source dataset, **not** a prediction of farm success. ML inference abstains if any of the seven required measured inputs is absent. Partial-input recommendations continue through the transparent agronomic fallback.

Only install model files from a trusted training process. Never load untrusted joblib files: joblib/pickle artifacts can execute code when loaded.

## Disease and yield models

- `disease_model.joblib`: compatible estimator with `predict_proba` and `classes_`; RGB 224x224 flattened float input scaled to [0,1]. Expert-labelled local images and farm/source-grouped evaluation are required.
- `yield_model.joblib`: estimator accepting `[area_acres, baseline_yield_per_acre, weather_factor, soil_factor]`; output is quintals. Validate on held-out districts/seasons and report prediction ranges.

Neither disease nor yield model is included or claimed trained here.
