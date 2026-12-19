# SmartAgro AI — upgraded starter release

A Flask + SQLite agriculture planning application. The latest supplied archive was inspected and upgraded in place; this is **not** a React/FastAPI application.

## Run locally

1. Install Python 3.10 or newer.
2. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   # Windows: .venv\\Scripts\\activate
   # macOS/Linux: source .venv/bin/activate
   ```
3. Install dependencies: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env`, set a long random `SECRET_KEY`, and optionally configure service keys.
5. Start: `python app.py`
6. Open http://127.0.0.1:5000 and register a farmer account.

No default administrator account/password is created.

See `V4.7_RELEASE_NOTES.md` for the latest UI, comparison, AI image and mandi reliability fixes.

## Included working modules

- Farmer registration/login, password hashing, sessions and CSRF-protected POST forms.
- SQLite storage with per-user farm ownership.
- Farm records and rule-based crop recommendations (heuristic, not a probability).
- Crop comparison and what-if simulation.
- Crop health journal and activity calendar.
- Irrigation volume estimate, nutrient screening, profit/break-even calculator.
- Generic weather-based pest-risk screening and harvest-date estimator.
- AI farming assistant via Groq when configured; current weather and short climate outlook via Open-Meteo (no API key required).
- Crop image upload with explicit no-model diagnosis status.
- Community posts and PDF farm summary.
- English/Kannada navigation translations.
- PWA manifest, service worker, offline fallback and app icon.
- **Added in this upgrade:** persistent seed research notes, crop rotation plans, intercropping plans, and harvest stock/storage records with add/delete operations.

## Features that deliberately require external data or validated models

Automated crop disease and weed classification need compatible trained models, labels and evaluation data. Yield prediction needs representative regional/crop/season training data. Live mandi prices need a supported provider and market mapping. Government scheme eligibility must be checked against current official sources. Digital twin and climate-risk forecasts require plot/sensor/forecast data and validated models. Seed variety recommendations need a verified regional catalogue. These modules do not fabricate outputs.

Crop suitability scores, pest risk and irrigation calculations are planning aids, not agronomic guarantees. Confirm high-impact decisions with local KVK/agricultural extension professionals.

## Automated smoke tests

After installing requirements, run:

```bash
python -m unittest discover -s tests -v
```

Smoke tests cover public/PWA routes, registration, navigation destinations, stock CRUD and saving crop plans. They do not replace model validation, external API tests, browser/device testing or a production security review.

## Environment and deployment

See `.env.example`. Keep secrets out of source control. `GROQ_API_KEY` and `WEATHER_API_KEY` are optional. `MARKET_API_KEY` is reserved and not currently consumed.

For Render: build with `pip install -r requirements.txt` and start with `gunicorn app:app`. **Mount a persistent disk** (for example at `/var/data`) and set `DATA_DIR=/var/data` in the Render service environment. Also set a long random `SECRET_KEY` and `COOKIE_SECURE=true` behind HTTPS. The app now stores its SQLite database, uploads, reports and fallback session-signing key under `DATA_DIR`; it also migrates an existing root-level `smartagro.db`, uploads and reports into that directory on first startup when the destination is empty. Without a persistent disk, the hosting provider may erase local files during redeploys/restarts, so saved records cannot be guaranteed. For multiple app instances or higher traffic, use managed PostgreSQL instead of SQLite. Add backups, rate limiting, monitoring and a proper administrator provisioning workflow before public deployment.


## Newly integrated intelligence modules

- **Government schemes:** curated Indian central and Karnataka scheme catalogue with official portal links and search. Eligibility is checked by the issuing department, not inferred by this app.
- **Satellite land mapping:** satellite/street basemap, manual polygon drawing, area calculation and saved GeoJSON plot boundaries. It is not cadastral auto-detection or a legal survey.
- **Groundwater intelligence:** rainfall volume and user-assumed recharge/runoff screening with CGWB and India-WRIS links. It is not a measured aquifer model.
- **Crop disease screening:** upload workflow with optional `models/disease_model.joblib` inference; low-confidence predictions abstain. No trained model weights are bundled.
- **Yield prediction:** optional `models/yield_model.joblib`; otherwise a clearly labelled scenario estimate. See `scripts/train_yield_model.py`.
- **Live mandi prices:** data.gov.in adapter. Set `DATA_GOV_IN_API_KEY` in `.env`; `MARKET_RESOURCE_ID` can override the default Agmarknet resource.

See `FEATURE_STATUS.md`, `DATASET_AND_ML_GUIDE.md`, `models/README.md` and `V3.5_RELEASE_NOTES.md` for setup and model contracts.


## Advanced model setup

### Weed Detection model
Prepare expert-labelled images in class folders, then run from the project root:

```bash
python scripts/train_weed_model.py dataset/weeds --output models/weed_model.joblib
```

Copy the resulting `models/weed_model.joblib` into the deployed `models/` directory. The classifier must expose `predict_proba()` and class labels. Use field-diverse, licensed data and evaluate by farm/source rather than randomly mixing near-duplicate images.

### Existing AI Crop Doctor and Yield Prediction models
- Crop Doctor: provide a validated `models/disease_model.joblib` using the same 224×224 RGB flattened input contract.
- Yield Prediction: train `models/yield_model.joblib` using `scripts/train_yield_model.py` and regionally representative, multi-season data.

### Render environment variables
- `SECRET_KEY` — stable, long random secret for Flask sessions. The app creates a persistent fallback key in `DATA_DIR` if this is omitted, but explicitly setting it is recommended.
- `DATA_DIR` — persistent writable directory; on Render mount a disk at `/var/data` and set `DATA_DIR=/var/data`.
- `COOKIE_SECURE=true` — enable secure session cookies when the site uses HTTPS.
- `GROQ_API_KEY` — AI Farming Assistant.
- Weather uses Open-Meteo and does not require an API key; the hosting server must allow outbound HTTPS/DNS.
- `DATA_GOV_IN_API_KEY` — Live Market Prices.
- `MARKET_RESOURCE_ID` — optional override for the data.gov.in resource identifier.

Never commit `.env` or publish API keys. Add secrets in Render → Environment. API keys do not replace trained image/yield models.

## V3 location-aware features and service bookings

The V3 update adds GPS/address-aware satellite land mapping, current weather lookup, farm-profile-based climate reuse in crop recommendations, district-default mandi search, groundwater location mapping, and in-app cold-storage/machinery provider listings and booking requests. See `FEATURE_STATUS.md` for the exact capabilities and dependencies.

### Render environment variables

- `SECRET_KEY` — set a long random secret.
- Weather uses Open-Meteo without an API key.
- `DATA_GOV_IN_API_KEY` — data.gov.in API key for mandi observations.
- `MARKET_RESOURCE_ID` — optional resource ID override; default is the current configured mandi resource.
- `GROQ_API_KEY` — optional assistant integration.

GPS requires HTTPS and browser permission. Weather, mandi data and address geocoding require internet access. Provider bookings work once operators create listings; requests remain pending until the provider confirms them. No groundwater depth or crop diagnosis is fabricated when a verified data source/model is unavailable.

### V3.1 Crop Doctor and groundwater setup

For the optional AI image-screening path, add `GROQ_API_KEY` and set `GROQ_VISION_MODEL=qwen/qwen3.8-27b` (or another currently supported vision model available to your account). The app first uses `models/disease_model.joblib` if installed; otherwise it calls the vision endpoint. AI visual screening is not a validated disease classifier and must not be treated as a confirmed diagnosis or pesticide prescription. Groq's currently documented vision model IDs and availability can change; verify your account's model access before production use.

Groundwater observation import is available at Groundwater Intelligence. CSV header example:

```csv
latitude,longitude,depth_m,observation_date,well_name,source
12.9716,77.5946,8.4,2026-11-15,Example observation point,CGWB dataset name and release date
```

Only import authentic measurements with a traceable source. V3.1 plots imported observations but does not automatically download official CGWB/India-WRIS readings. A verified live government feed/API and its permitted access credentials are still required for unattended automatic updates.

Service providers can open **Provider Booking Management** from the navigation to accept, decline or complete farmer requests.


## V3.2 interface and live intelligence update

- Added three selectable appearance presets (forest, night and sunrise), subtle page/card motion, responsive photo banners and reduced-motion accessibility support. The chosen theme is stored in the browser.
- Climate Risk now uses Open-Meteo geocoding plus current conditions and a three-day forecast; it does not require an OpenWeather API key. It calculates a transparent weather-threshold screening level, not a calibrated agronomic risk prediction.
- Market Prices are displayed inside the SmartAgro page. Live mandi records still require a valid `DATA_GOV_IN_API_KEY`, correct `MARKET_RESOURCE_ID`, and outbound network access from the host. No sample prices are invented and the page does not send the farmer to the Agmarknet website.
- Photo banners use remote Unsplash image URLs and therefore require internet access in the user's browser.

## V3.3 — Commercial dashboard and visual intelligence

- Dashboard now includes an animated/polished farm activity chart driven by the signed-in user's saved farm, task, recommendation and journal counts.
- Added image-led agriculture panels and subtle hover/page motion, with the existing theme presets and reduced-motion accessibility behavior retained.
- Market Prices now includes an in-app modal-price comparison chart built strictly from returned data.gov.in observations. It does not create placeholder or sample market prices. Configure `DATA_GOV_IN_API_KEY` and verify `MARKET_RESOURCE_ID`; availability, freshness and market coverage depend on the provider.
- Climate Risk now displays a three-day min/max temperature chart and an embedded location map alongside its existing Open-Meteo threshold screening. It remains a short-range weather screening aid, not a seasonal climate forecast or crop-disease diagnosis.
- Charts use Chart.js; the climate map uses Leaflet and OpenStreetMap tiles. These browser assets require internet access. Agriculture photos are remotely loaded from Unsplash and may be unavailable if the image host blocks requests.
- Live market charts are only rendered when the provider returns valid modal prices. Weather chart/map are only rendered after a successful forecast lookup. No live provider credentials or data are bundled.


## Global Crop Photo Library
See `V3.7_GLOBAL_CROP_IMAGES_UPGRADE.md`. Sign in and open Crop Recommendation, then choose **Explore 133 crop photographs**.

## V3.8.2 crop recommendation upgrade

The Crop Recommendation and Crop Comparison pages now use a farmer-first input form with optional pH/NPK and other measurements, GPS/location-based weather context, text-only crop result cards, crop suitability/data-confidence indicators, and optional live mandi modal prices from data.gov.in. See `V3.8.2_RELEASE_NOTES.md`. Live market prices require `DATA_GOV_IN_API_KEY` and a verified `MARKET_RESOURCE_ID`; without those, prices are not fabricated.

## V4.0 crop intelligence upgrade

Crop recommendation, comparison and simulator share the nine-engine screening layer. See `V4.0_NINE_ENGINE_INTELLIGENCE.md` for engine definitions, score limitations and the workflow to train an optional supervised crop classifier from a provenance- and license-verified labelled dataset. Until a validated model artifact is installed, recommendations explicitly use the transparent agronomic fallback; no synthetic ML model is shipped.


## V4.1 India 2026 data upgrade

See `INDIA_2026_DATA_AND_ML_GUIDE.md` for verified Indian data sources, data import, provenance manifests, weather archive refresh, mandi refresh and the separate Karnataka district-yield benchmark trainer.

## Persistent database and farmer file storage (V4.2 storage upgrade)

SmartAgro currently uses SQLite for accounts and application records. It stores password hashes (Werkzeug), never plaintext passwords. The database file is `DATA_DIR/smartagro.db`; farmer uploads and generated reports are stored under `DATA_DIR/uploads` and `DATA_DIR/reports`. The `/my-files` page lets signed-in farmers upload and download private documents. File metadata is stored in the `uploaded_files` table and each file is placed in a per-user directory with a random stored filename.

### Required Render configuration

For a single Render web-service instance, create/attach a persistent disk and mount it at `/var/data`. In the Render service Environment settings set:

- `DATA_DIR=/var/data`
- `SECRET_KEY` to a long, randomly generated stable secret (keep the same value across deploys)
- `COOKIE_SECURE=true`

Deploy with the existing start command `gunicorn app:app`. Do not set `DATA_DIR` to the repository directory or `/tmp`. Without a persistent disk, Render's ephemeral filesystem can lose the SQLite database and uploaded files during redeploys/restarts. Back up `/var/data` regularly. SQLite is appropriate for a single web-service instance with modest traffic; if you scale to multiple instances or need concurrent high write volume, migrate to managed PostgreSQL before scaling.

### Existing deployment data

If the existing database is on the old ephemeral filesystem, attaching a new disk does not magically copy it. Before switching `DATA_DIR`, back up the old `smartagro.db`, `uploads/`, and `reports/`, then restore them into the mounted disk. The startup migration copies legacy local folders only when the destination is empty; it is not a substitute for a verified backup.

## V4.4 remaining intelligence modules

See `V4.4_REMAINING_MODULES.md` for the implemented Smart Irrigation, live Market Prices, District Crop History, Crop Growing Locations and seven-day Weather Insights workflows, their data dependencies, calculation assumptions and validation boundaries. The Karnataka APY CSV is not bundled; import the official file with `python scripts/refresh_india_data.py --apy-csv path/to/karnataka_apy.csv`. Live mandi observations require `DATA_GOV_IN_API_KEY`, a valid `MARKET_RESOURCE_ID`, provider API activation and outbound network access.


## V4.5 animated intelligence cards and saved results

See `V4.5_RELEASE_NOTES.md`. Crop recommendation submissions are saved to the farmer's account and can be reviewed/deleted from **Saved Results**. Result cards use exact crop-slug photographs from `static/crop-images/`; missing images are labelled pending rather than replaced with unrelated photos.

## V4.6 Smart Farming Suite

See `V4.6_RELEASE_NOTES.md` for the map search/size upgrade, weather forecast improvements, crop-specific AI image generation, functional farming workspaces and required provider configuration. Add `OPENAI_API_KEY` for on-demand AI crop photographs and `DATA_GOV_IN_API_KEY` for live Agmarknet observations. Groq chat/vision keys are required for AI Crop Doctor, Weed Detection and the AI Farming Assistant. No API secrets are included in the ZIP.
