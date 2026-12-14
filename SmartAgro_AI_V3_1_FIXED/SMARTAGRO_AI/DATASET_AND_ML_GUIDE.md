# Dataset and ML integration guide

## Crop recommendation classifier
1. Select a documented crop recommendation dataset with provenance and a license.
2. Confirm feature definitions and units (N, P, K, pH, temperature, humidity,
   rainfall and crop label).
3. Remove invalid rows, inspect class balance and split train/test data
   stratified by crop.
4. Build a scikit-learn Pipeline with preprocessing and RandomForestClassifier.
5. Evaluate macro-F1, per-class recall, confusion matrix and geographic leakage.
6. Save the fitted pipeline with joblib into `models/crop_recommender.joblib`.
7. Update the recommendation route to load that trusted artifact and validate
   feature order. Do not call raw model scores a farming-success probability.

## Disease and weed models
- Obtain a suitably licensed, regionally relevant dataset with expert labels.
- Split by farm/plant source to avoid near-duplicate leakage.
- Validate on field photographs, not only curated backgrounds.
- Record supported crops, diseases, class labels, limitations and model version.
- Integrate a TensorFlow/Keras or compatible model only after testing.
- Provide abstention for low-confidence or out-of-domain images.

## Yield model
Use local historical yield records with crop variety, area, season, soil,
irrigation and weather. Validate by season/region and report prediction ranges.


## Integrated application model contracts

### Disease image classifier
The Crop Doctor loads `models/disease_model.joblib` if present. It expects a scikit-learn-compatible estimator with `predict_proba` and `classes_`, trained on RGB images resized to 224×224 and flattened to 150,528 float features scaled to [0,1]. The app abstains when top class confidence is below 0.65. This contract is an integration interface, not a claim that a model or dataset is bundled. Validate with farm-level held-out images, per-class recall, calibration and expert-reviewed labels before field use.

### Yield estimator
The Yield page loads `models/yield_model.joblib` if present and passes one row with `[area_acres, baseline_yield_per_acre, weather_factor, soil_factor]`; the model output is expected in quintals. Without a model, the app labels the calculation as a scenario estimate, not machine learning. Train on local multi-season data and validate by season/district before deployment.

### Live mandi feed
Set `DATA_GOV_IN_API_KEY` and optionally `MARKET_RESOURCE_ID` in `.env`. The default resource ID is the data.gov.in Agmarknet daily price resource. Provider availability, schema and API quota can change; verify current API documentation and returned arrival dates. No fabricated prices are displayed if the feed is unavailable.

### Land and groundwater
Satellite mapping uses public basemap imagery and user-drawn polygons. The saved boundary is a planning aid and must not be represented as official cadastral geometry. Groundwater output is a rainfall/recharge scenario from user-supplied coefficients; it is not a CGWB observation or aquifer model.

## Training scripts
- Yield: `python scripts/train_yield_model.py path/to/yield_records.csv`. Required columns are listed in the script help. Inspect holdout MAE/R² and validate by district/season before using the model.
- Disease: `python scripts/train_disease_model.py path/to/labelled_images/`. Use one subfolder per class. The included starter script uses a random image split; for real deployment, replace it with farm/source-grouped holdouts to prevent leakage and evaluate with agricultural experts. It is a baseline trainer, not a substitute for a robust vision model.
