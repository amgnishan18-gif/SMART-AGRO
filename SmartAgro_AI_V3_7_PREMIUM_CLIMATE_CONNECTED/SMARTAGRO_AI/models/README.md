# Optional SmartAgro model artifacts

No trained weights or labelled datasets are bundled.

- `disease_model.joblib`: scikit-learn-compatible classifier with `predict_proba` and `classes_`; input is RGB 224×224 flattened float array scaled to [0,1]. Low confidence (<0.65) is rejected.
- `yield_model.joblib`: estimator accepting four features in order `[area_acres, baseline_yield_per_acre, weather_factor, soil_factor]`; output is quintals.

Only install models trained on appropriately licensed, expert-labelled regional data and validated on farm-level holdouts. Never deploy a model solely because it can load. Record model version, training data provenance, metrics, supported crops/regions and limitations.
