# SmartAgro project history and release notes

This file consolidates the original version notes and upgrade documentation. Sections are preserved under their original filenames.


---

## DATASET_AND_ML_GUIDE.md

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

---

## FEATURE_STATUS.md

# Feature status — SmartAgro AI

| Feature area | Current status | Boundary |
|---|---|---|
| Registration, login, sessions | Implemented | Needs production security review |
| Farm records | Implemented | SQLite persistence |
| Crop recommendation | Implemented | Rule-based heuristic, not ML probability |
| Crop comparison | Implemented | Uses entered crop data |
| What-if simulator | Implemented | Scenario estimate |
| Crop health journal | Implemented | User records |
| Farm calendar | Implemented | User tasks |
| Irrigation | Implemented | `/irrigation` uses indicative FAO seasonal crop-water ranges, entered seasonal rainfall, area and method-efficiency assumptions; not a field-calibrated schedule; unsupported crops abstain |
| Fertilizer advisor | Screening only | Does not prescribe dosage |
| Pest risk | Screening only | Generic weather heuristic |
| Harvest planner | Implemented | Date arithmetic estimate |
| Profit calculator | Implemented | Depends on user-entered assumptions |
| AI farming assistant | Conditional | Groq key and network required |
| Weather insights | Implemented, provider-dependent | `/weather` uses Open-Meteo geocoding/current conditions and seven-day forecast; GPS requires HTTPS and permission; internet/provider availability required |
| Crop Doctor | Image upload + optional inference | Uses `models/disease_model.joblib` when a compatible validated classifier is supplied; abstains below 65%; no model weights bundled |
| Weed detection | Not connected | Trained validated model absent |
| Yield prediction | Scenario estimator + optional ML inference | Uses `models/yield_model.joblib` when supplied; transparent scenario estimate otherwise; regional training data still required |
| Seed selection | Planning records | Verified regional catalogue absent |
| Crop rotation | Planning records | Agronomic review still needed |
| Intercropping | Planning records | Local compatibility validation needed |
| District crop history | Implemented with imported dataset | `/district-history` reads official Karnataka district APY CSV; dataset is not bundled and must be imported into `DATA_DIR/raw/` |
| Crop growing locations | Implemented with imported dataset | `/crop-locations` ranks districts by recent historical APY yield for exact crop/season; historical presence is not a suitability guarantee |
| Market prices | Implemented with provider-backed page | `/market-prices` filters actual data.gov.in records by state/district/commodity; first page up to 1,000 rows only; requires `DATA_GOV_IN_API_KEY`, valid resource ID, API activation and network access |
| Government schemes | Implemented catalogue | Curated central/Karnataka scheme directory with official portal links; eligibility remains on official systems |
| Storage management | Implemented | Stock inventory CRUD; no sensor alerts |
| Digital twin | Information page | Plot/sensor model absent |
| Climate risk | Information page | Forecast and crop-stage model absent |
| Crop insurance | Information page | Official insurer/scheme integration absent |
| Community hub | Implemented | Basic public posts; moderation tools limited |
| Reports | Implemented | Basic PDF farm summary |
| English/Kannada UI | Partial | Navigation and selected labels translated |
| PWA/offline | Basic shell | Browser/device verification required |

A feature is not production-ready solely because its navigation page exists. External services, trained models, validation datasets and deployment hardening are separate requirements.

| Satellite land mapping | Implemented | Leaflet satellite/street layers, user-drawn GeoJSON polygons, calculated area and per-user SQLite persistence; not cadastral auto-detection |
| Groundwater intelligence | Screening calculator | Rainfall-volume and assumed recharge/runoff balance; not measured aquifer data or borewell assessment |


## Upgrade notes — premium dashboard and advanced workspaces

- Dashboard: redesigned command-centre layout, responsive quick actions, animated accents, reduced-motion accessibility support.
- Weed Detection: image upload workflow added; requires `models/weed_model.joblib` trained with `scripts/train_weed_model.py`.
- Digital Twin: transparent input-based scenario screening added; not a calibrated sensor digital twin.
- Climate Risk: current-weather threshold screening uses `WEATHER_API_KEY`; not a seasonal forecast or crop-specific disease model.
- Crop Insurance: application-readiness checklist and official PMFBY portal link; no insurer eligibility, quote or claim integration.
- Government Schemes: searchable official directory and farmer profile inputs; eligibility must still be verified by the scheme authority.
- Live Market Prices: existing data.gov.in adapter retained; requires a valid key, resource ID, provider access and matching filters.
- AI Crop Doctor: existing optional local classifier workflow retained; requires a validated `models/disease_model.joblib`.
- Yield Prediction: existing local model / transparent scenario workflow retained; requires regional training data for credible ML forecasts.

No API secrets or trained model weights are bundled. The application labels screening/scenario outputs and does not fabricate live observations.

## V3 location and services upgrade (December 2026)

- Satellite land mapping now supports village/address search (OpenStreetMap Nominatim), browser GPS centering, satellite/street layers, polygon drawing and acreage calculation. Boundaries remain user-drawn and are not legal cadastral surveys.
- Weather Insights accepts browser GPS coordinates or a village/district/city search and can automatically use the most recently saved farm address. It displays current conditions from OpenWeather.
- Crop recommendation now reuses live weather from GPS or the saved farm address and preselects soil/water from the saved farm. N, P and K are explained in farmer-friendly language and remain optional soil-test values; weather does not measure soil nutrients. Indian Kharif/Rabi/Zaid labels are explained in the form.
- Market prices now default to the user's saved state/district and allow a blank commodity filter to request all commodities in the first provider page (up to 100 records). Pagination and provider coverage still depend on the data.gov.in resource.
- Groundwater Intelligence supports address/GPS search and an embedded map, plus weather context. It explicitly does not invent groundwater depth; measured levels require a verified CGWB/India-WRIS monitoring feed.
- Added in-app provider listings, cold-storage / harvester / tractor discovery, farmer booking requests, and a provider booking-status page. Providers must register and confirm availability; no fake inventory is supplied.
- Climate risk continues to use live current weather thresholds; it is not a seasonal forecast. Configure WEATHER_API_KEY.

### External configuration and remaining dependencies

- Set `WEATHER_API_KEY` in Render for live weather and climate screening.
- Set `DATA_GOV_IN_API_KEY` and verify `MARKET_RESOURCE_ID` for mandi prices.
- Browser GPS requires HTTPS and the farmer's permission. Address search depends on OpenStreetMap Nominatim availability and usage policy.
- The Crop Doctor still requires a validated compatible `models/disease_model.joblib`; no trained disease weights are included. A real model must be trained and validated for the crop/disease classes you intend to support.
- Government scheme cards provide an in-app searchable directory and official application information. Actual submission/authentication is not automated where government portals require identity verification or their own workflow.
- Cold-storage and machinery booking requests are in-app, but service operators must publish listings and confirm each request. Payment processing, live fleet tracking, and provider verification are not included.

## V3.1 follow-up: close remaining implementation gaps

- Crop Doctor now tries a locally installed compatible classifier first, then an optional image-capable Groq vision endpoint. The default vision model is `qwen/qwen3.8-27b`; configure `GROQ_API_KEY` and optionally `GROQ_VISION_MODEL`. The result is explicitly visual triage, not a validated crop-disease diagnosis, and the prompt prohibits pesticide dosage instructions. Provider/model access, quotas and costs apply.
- Groundwater now has an in-app CSV import and interactive map/table for point observations. Required CSV headers: `latitude,longitude,depth_m`; optional: `observation_date,well_name,source`. Imported values are displayed with their provenance and date. This is an operational data-ingestion feature, not an automatic live CGWB/India-WRIS feed. Do not label a user-uploaded CSV as government-verified unless its source is actually verified.
- Added a Provider Booking Management item to navigation. Operators can view incoming requests and update status; farmers can view their own requests. Provider listings remain operator-supplied and availability is not guaranteed until accepted.
- Flask runtime tests could not be executed in this build environment because Flask is not installed and package installation was blocked by unavailable network access. Python syntax compilation and archive integrity checks are performed instead.

## V3.8.2 crop recommendation details

- Crop Recommendation and Crop Comparison use text-only responsive crop cards (no crop/field photos in these result lists).
- pH, N, P, K, rainfall and temperature are optional; blank inputs remain unknown.
- Browser GPS and saved farm location can supply weather context. Live weather temperature is reused when manual temperature is blank; humidity/current precipitation are shown as context, not as soil measurements or seasonal rainfall.
- Crop cards show season, duration, water demand, preferred soil, pH/rainfall/temperature ranges, indicative NPK reference ranges, reasons, pest scouting focus, and data confidence.
- Current mandi modal prices can be shown from actual data.gov.in records when configured. No fabricated price is displayed when no provider observation matches.

## V4.4 code-audit correction

The V4.4 repair adds a dedicated satellite mapping workflow and repairs the My Farms workflow in the application source. The map supports farmer-drawn GeoJSON polygon boundaries and an approximate area calculation; it is not automatic cadastral detection or verified land surveying. Farm records can be created, listed and deleted by their owner. Other modules listed as conditional, screening-only or placeholders above retain those limitations unless separately implemented and validated.


## V4.10 feature completeness audit (honest implementation boundaries)

The following areas are present in navigation but should not be represented as fully featured/production-grade without additional data, models or provider integrations:

- **Groundwater Intelligence:** map and user-imported well observations plus rainfall context; no verified live CGWB/India-WRIS feed, aquifer model, borewell yield estimate or recharge guarantee.
- **Climate / Climate Risk:** current and short-range weather screening; no calibrated seasonal outlook, official alert integration or crop-stage disease-loss probability model.
- **Smart Irrigation:** indicative crop-water calculation; no field sensor/soil-moisture telemetry or locally calibrated daily irrigation schedule.
- **Fertilizer Advisor:** general nutrient screening; no soil-test-calibrated product and dose prescription.
- **Seed Selection:** planning guidance; no verified district-wise variety catalogue, seed availability or dealer stock feed.
- **Crop Rotation / Intercropping:** planning suggestions; local disease, soil, water, market and variety compatibility need agronomist-reviewed regional rules.
- **Pest Risk:** generic screening; no validated pest-specific forecasting model or local surveillance feed.
- **Weed Detection:** image upload/analysis workflow only; no validated weed classifier weights bundled.
- **Yield Prediction:** transparent scenario calculation unless a compatible trained model and representative local data are installed; not a guaranteed yield forecast.
- **Profit Calculator:** arithmetic based on farmer-entered cost, yield and sale price; no guaranteed market price or cost database.
- **Government Schemes:** directory and official links; eligibility determination and application submission remain on official systems.
- **AI Farming Assistant / Crop Doctor:** require configured AI provider credentials and network; outputs are advisory and may be unavailable due to provider limits.

V4.10 adds selectable font families and a high-contrast black-text light theme. The font menu includes Latin and Indic-script families; remote Google Fonts loading requires internet access, with system fallback if unavailable. Night mode intentionally uses light text rather than black to preserve contrast.

---

## INDIA_2026_DATA_AND_ML_GUIDE.md

# SmartAgro V4.1 — India 2026 data and intelligence upgrade

## What this release changes

This release adds a source-aware Indian agricultural data ingestion workflow and a separate Karnataka district-yield ML benchmark trainer. It preserves the existing nine-engine crop recommendation and the transparent fallback.

**No dataset or trained model is fabricated or silently bundled.** The supplied V4.0 project did not contain a genuine labelled crop CSV or an installable crop classifier. This release therefore adds repeatable acquisition/import and training tools rather than claiming an ML model has already been trained.

## Data sources and the year distinction

| Data domain | Source | Actual observation coverage | Correct use |
|---|---|---|---|
| Karnataka district APY | Ministry of Agriculture / DES, catalogued by Dataful | 1997-98 to 2024-25; catalogue updated 15 Sep 2026 | District crop area, production and yield history |
| Mandi prices | Agmarknet / data.gov.in | Daily, subject to market reporting and provider availability | Current market price context |
| Soil tests | Soil Health Card portal/export | Depends on sample and export dates | Actual soil sample context |
| Weather archive | Open-Meteo archive | Requested dates/coordinates | Gridded historical climate context |
| Live weather | Existing Open-Meteo forecast integration | Current and forecast period | Current local conditions |

A catalogue page updated in 2026 does **not** mean all agricultural observations are from 2026. Karnataka APY observations currently extend through fiscal year 2024-25. The source page explicitly reports that time span and the September 2026 catalogue update.

Sources:
- Karnataka APY dataset: https://dataful.in/datasets/4561/
- DES crop APY reports: https://data.desagri.gov.in/website/crops-apy-report-web
- Agmarknet daily mandi catalogue: https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi
- Agmarknet API status/details: https://data.gov.in/apis/9ef84268-d588-465a-a308-a864a43d0070
- Soil Health Card portal: https://soilhealth.dac.gov.in/
- Open-Meteo historical weather API: https://open-meteo.com/en/docs/historical-weather-api

## Step 1 — import genuine Karnataka APY CSV

Download the CSV from the Karnataka APY catalogue and preserve its original filename/source notes. Then run from the `SMARTAGRO_AI` directory:

```bash
python scripts/refresh_india_data.py --apy-csv path/to/karnataka_apy.csv
```

The tool copies the original CSV into `data/raw/`, counts rows, computes SHA-256, and writes `reports/india_2026_data_manifest.json`.

The APY file is district-level aggregated data. It is **not** suitable as the target label for the farm-level crop suitability classifier. It can support district yield history and the separate yield benchmark below.

## Step 2 — import soil sample export

```bash
python scripts/refresh_india_data.py --soil-csv path/to/soil_health_card_export.csv
```

Keep the original sample date, district/village identifiers, sample depth, test method and units. Do not infer missing farm values from district averages.

## Step 3 — collect historical weather for a farm coordinate

Example for Bengaluru coordinates:

```bash
python scripts/refresh_india_data.py --weather-lat 12.97 --weather-lon 77.59 --weather-start 2021-01-01 --weather-end 2026-12-15
```

This produces a weather CSV and manifest. Open-Meteo archive values are gridded/reanalysis estimates, not direct farm rain-gauge observations.

## Step 4 — refresh mandi observations

Set `DATA_GOV_IN_API_KEY` and optionally `MARKET_RESOURCE_ID`, then run:

```bash
python scripts/refresh_india_data.py --mandi
```

The data.gov.in catalogue currently describes the daily Agmarknet resource, but its API page may show that API access is unavailable until requested/activated. If the API returns an error, request access through the official page or use the existing configured market integration. The script fails visibly and never creates sample prices.

Mandi prices are ₹/quintal and vary by market, commodity, variety and date. Always display market, date, modal/min/max price and freshness.

## Step 5 — train a district-level yield benchmark

After importing APY:

```bash
python -m pip install -r requirements.txt
python scripts/train_karnataka_yield_model.py data/raw/karnataka_apy.csv
```

The trainer:
- uses district, crop, season, fiscal year and cultivated area;
- predicts historical yield in kg/ha;
- holds out the latest reported year chronologically;
- compares Random Forest and Extra Trees;
- reports MAE, RMSE and R²;
- records dataset SHA-256 and source;
- marks the artifact `district_benchmark_only`.

This model is **not** the crop suitability classifier and must not be presented as farm yield certainty. It is not automatically inserted into farmer-facing recommendations.

## Step 6 — train the farm-level crop suitability classifier

Use the existing `scripts/train_crop_model.py` only with genuine labelled farm/trial data that has compatible measured features and documented labels. Do not train it on district APY aggregates or weather-only synthetic rows. For regional production use, require farm/site/district/season held-out validation and expert review.

## Current-year policy

- Store both `catalogue_updated_at` and each row's actual observation date/year.
- Never label 2024-25 APY rows as 2026 observations merely because the catalogue was updated in 2026.
- Current weather and mandi prices may be 2026 observations if their returned timestamps confirm it.
- Historical datasets may be used for training, with time-aware validation.
- If no fresh record exists, show “latest available” with its date, not “live”.

## Deployment

No new Render environment variables are mandatory for the data import tools. For the existing live mandi integration, configure:
- `DATA_GOV_IN_API_KEY`
- `MARKET_RESOURCE_ID` (default resource ID is already configured)

Keep `DATA_DIR` on the existing persistent disk. Do not delete the existing SQLite database or uploads during deployment.

## Step 6 — show district history beside farmer recommendations

After importing the official Karnataka APY CSV as `data/raw/karnataka_apy.csv`, the Crop Recommendation page reads it as a separate context layer. The farmer must enter/select a district and a growing season to see crop-specific yield references. The page shows the latest year available for the district, the crops recorded in that district, and (when matching records exist) the recent district yield median and interquartile range in kg/ha. It uses only the imported APY observations and never substitutes district averages for the farmer's soil, weather or farm measurements.

These yield figures are historical district benchmarks, not a forecast for an individual farm. No farm-specific yield estimate is produced by this integration. A crop with no matching district/season records is shown without a yield figure. District records are not used to increase or decrease the farm suitability score.

The official Karnataka APY file currently lists 36,064 rows, 12 columns and coverage from 1997-98 through 2024-25; its catalogue page was updated 15 September 2026. The `unit` field specifies yield in kg per hectare. Some crop series in the source are only available through earlier years, as noted on the catalogue page.

---

## TESTING_CHECKLIST.md

# SmartAgro AI testing checklist

## Automated smoke tests

Run `python -m unittest discover -s tests -v` after installing `requirements.txt`.

- [ ] Public home and PWA manifest/service-worker/icon return successfully.
- [ ] Farmer registration works with CSRF protection.
- [ ] Login/logout works.
- [ ] All registered dashboard navigation destinations respond.
- [ ] Harvest stock can be added, listed and deleted.
- [ ] Seed, rotation and intercropping plans persist per user.

## Manual and integration tests still required

- [ ] Duplicate email and weak-password validation.
- [ ] Cross-user farm, journal, stock, plan and upload access is denied.
- [ ] Farm create/delete and every form validation path.
- [ ] Crop recommendation, comparison and simulator calculations checked against known inputs.
- [ ] Irrigation calculations checked against the documented FAO seasonal ranges and assumptions; paddy field losses are not included.
- [ ] PDF report opens and contains expected farm data.
- [ ] Kannada text checked visually on desktop and mobile.
- [ ] Groq assistant tested with valid, missing and invalid credentials.
- [ ] Open-Meteo geocoding, current conditions, seven-day forecast and GPS permission behavior tested; unavailable location shows a useful error.
- [ ] Crop Doctor and Weed Detection remain marked as no-model until validated models are installed.
- [ ] Live mandi page tested with a valid data.gov.in key/resource and with missing/invalid credentials; no sample prices appear.
- [ ] PWA install/offline behavior checked in target browsers.
- [ ] Mobile layout checked for overflow and accessibility.
- [ ] Production HTTPS, secure cookies, backups, rate limiting and deployment persistence reviewed.

Do not mark external APIs or machine-learning modules complete based solely on the UI being present.

## V3.4 additions
- [ ] Visit `/profile`, update name/mobile/state/district, save and reload to confirm persistence.
- [ ] Confirm email-like district values are rejected by the profile form.
- [ ] Open `/climate-risk`, submit a farm location and confirm the route responds (not HTTP 405); live forecast still requires internet access to Open-Meteo.
- [ ] Search mandi data with commodity/state/district/market/variety/date filters; confirm results are provider data only.
- [ ] Confirm a malformed or unavailable data.gov.in key/resource displays a useful error and does not show invented prices.
- [ ] Confirm all navigation modules render their photographic cover and reduced-motion preference disables animation.
- [ ] Confirm weed assessment continues to show a clear model-not-installed warning until a validated model is installed.


## V4.4 intelligence additions
- [ ] Import official Karnataka district APY CSV and verify latest observation year, district history, crop-specific historical yields and crop-location results.
- [ ] Confirm `State Total` aggregate rows are never presented as growing districts.
- [ ] Confirm APY data is described as district history, not a farm-level yield prediction or present-day suitability guarantee.
- [ ] Test mandi filters for Karnataka, district and commodity; check arrival dates and ₹/quintal units.
- [ ] Test irrigation for supported and unsupported crops, all area units, rainfall, and drip/sprinkler/surface efficiency assumptions.
- [ ] Confirm the irrigation result labels seasonal water requirement as an estimate; paddy land preparation and seepage/percolation are excluded.
- [ ] Confirm district history and crop locations explain when the APY CSV is missing or has unsupported columns.

---

## V3.3_RELEASE_NOTES.md

# SmartAgro AI V3.3 — Commercial dashboard upgrade

## Included
- Responsive dashboard activity chart using the current user's database records.
- Agriculture photo panels and animated visual treatments.
- Mandi modal-price comparison chart based on real data.gov.in response records.
- Climate three-day temperature chart and embedded geocoded location map.
- Retains the existing light/night/sunrise theme controls and reduced-motion support.

## Required external services
- Mandi: set `DATA_GOV_IN_API_KEY` and confirm the `MARKET_RESOURCE_ID` is the correct Agmarknet resource. A valid API key alone does not guarantee that a given resource/filter returns records.
- Climate: Open-Meteo geocoding and forecast APIs are used without a paid API key, but internet access is required.
- Maps: Leaflet and OpenStreetMap tiles require internet access.
- Photos and charts: Unsplash image URLs and Chart.js CDN require internet access.

## Data integrity
- No sample mandi values are shown as live prices. The chart only uses numeric `modal_price` fields returned by the configured data provider.
- Weather risk remains a transparent threshold screen based on current conditions and a three-day outlook. It is not a seasonal forecast, a crop-specific disease prediction, or agronomic advice.
- Map marker represents the geocoded place returned for the entered location; it is not a surveyed farm boundary.

## Validation
- Python source syntax compilation passed.
- Jinja template parsing is checked separately during packaging.
- Full Flask runtime / browser tests require installing `requirements.txt` and testing with working external network access and valid API credentials.

---

## V3.4_RELEASE_NOTES.md

# SmartAgro AI V3.4 — Premium UI and workflow fixes

## Visual refresh
- Updated typography to Manrope with Inter and Noto Sans Kannada fallbacks.
- Increased navigation, heading, form and card readability.
- Added animated sidebar entry, active-link indicator, hover motion, card transitions and page reveal effects.
- Added photographic cover panels for the Dashboard and all 32 other navigation workspaces (Dashboard retains its dedicated hero/dashboard photography).
- Kept the three existing themes and reduced-motion accessibility behavior.

## Farmer profile
- Added `/profile` with editable full name, mobile, state and district.
- Saves profile details to the existing users table and pre-fills profile-based modules.
- Rejects email-like values in state/district to prevent the market-filter issue visible in the supplied screenshot.
- Added profile shortcut in the top navigation and Settings.

## Market prices
- Expanded the in-app data.gov.in search with commodity, state, district, APMC market, variety, arrival-date range and result-limit filters.
- Added reset filters and clearer API failure diagnostics without exposing the API key.
- Clears an email mistakenly saved as the district and prompts the user to correct the profile.
- Charts and tables continue to display provider-returned observations only; no fabricated prices.
- Environment variables remain `DATA_GOV_IN_API_KEY` and `MARKET_RESOURCE_ID`.

## Climate risk
- Fixed the friendly `/climate-risk` route to accept POST as well as GET. Previously the route alias was GET-only, which caused the reported HTTP 405 on form submission.
- The workspace continues to use Open-Meteo geocoding and forecast APIs without a paid weather key.

## Weed assessment
- Improved the missing-model notice and points to `scripts/train_weed_model.py` and `models/weed_model.joblib`.
- No unvalidated model or species prediction is fabricated. A real labelled training dataset and validation are still required.

## Upgrade safety
- Retains the existing SQLite schema, `DATA_DIR` persistence behavior and user records. Back up the database before deployment as usual.

---

## V3.5_RELEASE_NOTES.md

# SmartAgro AI V3.5 — Reliability & Farm Intelligence Update

## Highest-priority persistence correction

- Startup migration now checks both legacy database locations: project-root `smartagro.db` and the previous V3.x default `data/smartagro.db`.
- It also migrates the prior `.secret_key`, uploads and reports into the configured persistent `DATA_DIR` when those files are not already present.
- SQLite now enables WAL mode, foreign keys and a normal synchronous setting for better concurrent access.
- Authenticated sessions are refreshed as permanent sessions with a 30-day lifetime. A stable `SECRET_KEY` and persistent disk are still required across deploys.

**Render requirement:** create a Persistent Disk mounted at `/var/data`; set `DATA_DIR=/var/data`, a stable random `SECRET_KEY`, and `COOKIE_SECURE=true`. Without the disk, the host may erase SQLite and the fallback key on redeploy/restart. Do not delete the old deployment's disk until migration and record counts are verified. Back up first.

## Weather and climate

- Weather Insights now uses Open-Meteo current conditions and geocoding; no `WEATHER_API_KEY` is required.
- When Weather Insights opens without loaded data, it requests browser GPS permission and loads current conditions if permission is granted. Users can still search a place or press the GPS button.
- Climate Risk accepts both a place name and GPS coordinates, explicitly posts to `/climate-risk`, and uses Open-Meteo current conditions plus a three-day outlook.
- Climate risk is a transparent threshold screen, not a seasonal forecast, disease diagnosis or agronomic guarantee.

## Groundwater

- The map is now visible even when no readings have been imported; address search and GPS can locate the map.
- Imported well measurements are plotted with dates and source information.
- Important limitation: ordinary optical satellite maps cannot directly measure groundwater depth. Actual depth requires monitoring-well/CGWB/India-WRIS observations or geophysical survey data. No depth estimate is fabricated.

## Market prices

- Commodity, state, district, market/APMC, variety, arrival date and record-limit filters are available in the page.
- State and commodity are dropdown filters; Karnataka district options are provided for common APMC searches.
- Provider errors show a safe error class/HTTP status without echoing the API-key-bearing request URL.
- Live values still require a valid data.gov.in key, correct resource ID, dataset access and working outbound network from the host.

## Crop planning and presentation

- Crop rotation can generate a rule-based shortlist using previous crop family, season, water availability and a 7-day Open-Meteo rain/temperature outlook when location lookup succeeds.
- Crop comparison displays soil, season, water, duration, temperature range and reference rainfall.
- What-if simulation displays the suitability score, factors and limitations for each candidate.
- Dashboard gains more photo-led feature panels, a collapsible animated sidebar and selectable UI fonts (Manrope, Inter, Nunito, Poppins and Roboto). Existing module photo covers remain.

## Model-dependent features

Weed species identification remains disabled until a validated `models/weed_model.joblib` is trained with a labelled, regionally relevant dataset and evaluated. The release does not invent species predictions or herbicide recommendations.

## Verification performed in this build environment

- `python -m py_compile app.py` passed.
- 38 embedded Jinja template strings parsed successfully.
- ZIP integrity checked after packaging.
- Full Flask/browser/API tests could not run here because Flask dependencies are not installed and package network access is unavailable. Run the project's smoke tests after installing `requirements.txt` in the deployment environment.

---

## V3.6_RELEASE_NOTES.md

# SmartAgro AI V3.6 — Live services & visual refresh

## Changes

- Loaded the actual Google Fonts files for Manrope, Inter, Nunito, Poppins and Roboto. The font selector now changes the active body font and persists the choice in the browser.
- Increased dashboard visual hierarchy with a photographic hero panel, motion effects, improved card transitions and reduced-motion accessibility support.
- Fixed a broken dashboard photo URL.
- Weather Insights now requests a three-day Open-Meteo outlook and renders daily high/low temperatures and rain probability. It uses a saved farm/profile location when available; GPS requires browser permission and HTTPS.
- Climate Risk form no longer blocks GPS submission because the text location field is empty. GPS submission fills a neutral label while coordinates drive the forecast lookup. The existing `/climate-risk` alias accepts GET and POST.
- Groundwater map now includes street/satellite basemap switching, verified well-marker display, and a Bhuvan NRSC portal panel/link. Bhuvan may block iframe embedding; the direct portal link is provided as fallback. Satellite imagery does not directly measure groundwater depth.
- Crop rotation suggestions use photographic cards, with rule-based crop-family/season/water explanation retained.
- Market prices use a configurable `MARKET_API_BASE_URL`, retry transient HTTP failures, keep API keys out of displayed errors, support a typed district for all states, and retain commodity/state/market/variety/date/record filters.
- Government scheme discovery adds in-page search, eligibility-group and central/state filters, plus brief eligibility/document summaries. Summaries are guidance only and do not certify eligibility or submit applications.

## Market API troubleshooting

A `requests.ConnectionError` means the server did not receive an HTTP response. It is not proof that the API key is invalid. Check Render outbound DNS/HTTPS connectivity, the resource ID, key, data.gov.in resource access, and whether the hosting network can reach `api.data.gov.in`. HTTP 401/403 indicates credentials/access; HTTP 404 usually indicates a wrong resource ID; HTTP 429 indicates rate limiting. Keep `DATA_GOV_IN_API_KEY` private.

## Known limitations

- Live market prices require working data.gov.in credentials, a published resource and outbound HTTPS from the host. The app will not show fabricated prices.
- Browser GPS requires HTTPS and user permission; if denied, use the saved farm/profile district or type a location.
- Bhuvan can restrict third-party iframe embedding. The Bhuvan portal button remains available if embedded view is blocked.
- Groundwater depth requires real well observations or geophysical data; satellite imagery is not a direct groundwater-depth sensor.
- Scheme eligibility changes with official notifications. In-app summaries are informational, not legal/official approval.

---

## V3.7.1_CROP_LIBRARY_UPGRADE.md

# SmartAgro V3.7.1 — Crop library upgrade

## Included
- A crop photo library page at `/crop-library` (login required).
- Exact-slug local image endpoint at `/api/crop-image/<slug>`.
- Supported local assets: `.webp`, `.jpg`, `.jpeg`, `.png`.
- No random fallback, no image search, no Wikimedia, no Unsplash.
- `CROP_IMAGE_AUDIT.csv` lists all 133 crops and tracks source URL and licence/attribution.
- `scripts/audit_crop_images.py` audits local asset presence, duplicate extensions, and SHA-256 hashes.

## Add an approved photo
1. Obtain a crop-only photo from Pexels or Pixabay under terms permitting use in this project.
2. Check that the actual subject is the named crop (not a field, landscape, or a different crop).
3. Convert to WebP where practical and name it with the exact slug in the CSV (e.g. `rice.webp`).
4. Record the original asset page URL and licence/attribution in `CROP_IMAGE_AUDIT.csv`.
5. Run `python scripts/audit_crop_images.py` and visually review the image before marking it approved.

A present file is not automatically verified. The audit script does not claim visual identity or legal clearance. Missing images intentionally remain placeholders.

## Verification note
The supplied source archive contained 133 crop catalogue entries but no verified crop photo assets. This upgrade installs the library workflow and runtime endpoints; it does not claim that 133 photographs have been sourced or visually verified.

---

## V3.7_CROP_PHOTO_INTEGRATION_FIX.md

# SmartAgro V3.7 crop photo integration fix

- No Wikimedia, Wikimedia API, Unsplash, or runtime image search is used.
- No random or first-result image selection is permitted.
- Crop images are served only from `static/crop-images/<crop-slug>.<ext>` using the exact catalogue slug.
- Supported local formats: WebP, JPG, JPEG and PNG.
- Missing verified images show a neutral placeholder, never a different crop or field landscape.
- The shared `/api/crop-image/<slug>` resolver serves all crop-specific modules.

Add a visually verified crop-only photo using the exact slug, e.g. `rice.webp`, `wheat.jpg`, `groundnut.png`. Review image identity and usage rights before deployment.

A full runtime smoke test requires installing `requirements.txt` and starting Flask.

## V3.7.1 library management upgrade

- Added authenticated `/crop-library` page listing all 133 catalogue entries and showing installed-vs-pending status.
- Added `/api/crop-image/<slug>` with strict catalogue allow-listing and exact-slug local asset lookup.
- Lookup order is WebP, JPG, JPEG, PNG. Unknown slugs return 404; known crops without an installed file return `not_found` and no substitute URL.
- Added `CROP_IMAGE_AUDIT.csv` with one row per catalogue crop and fields for asset status, source URL, and licence/attribution tracking.
- Added `scripts/audit_crop_images.py` to audit filenames and hashes.
- The audit deliberately distinguishes an asset being present from it being visually verified and licence-cleared.
- A full set of 133 verified photographs is not included yet: no source assets were available in the supplied ZIP, and no unverified/incorrect photos were fabricated or substituted.

---

## V3.7_GLOBAL_CROP_IMAGES_UPGRADE.md

# SmartAgro AI V3.7 - curated crop photo library

The app uses only curated local crop-only photos. No Wikimedia, Unsplash, or runtime search is used. A local image is displayed only when an exact slug-named asset exists under `static/crop-images/`; otherwise a neutral placeholder is shown. This prevents incorrect crop photos and field landscapes.

---

## V3.7_GROUNDWATER_CLIMATE_INTEGRATION.md

# SmartAgro AI V3.7 — Groundwater Climate Integration

## Connected data services

- Historical rainfall and relative humidity: Open-Meteo Historical Weather API (ERA5/ERA5-Land reanalysis). Hourly precipitation and 2 m relative humidity are aggregated into monthly rainfall totals (mm) and mean relative humidity (%) for the six most recently completed calendar months.
- Six-month outlook: Open-Meteo Seasonal Forecast API using the ECMWF seasonal seamless model (EC46/SEAS5). 6-hourly precipitation and relative humidity are aggregated into the next six calendar months.
- Geocoding: Nominatim OpenStreetMap is used server-side when a place name is entered instead of coordinates.

## Interpretation and limitations

Historical gridded reanalysis is not a local rain-gauge observation. The ECMWF seasonal outlook is a model-based regional outlook at approximately 36 km resolution, is not bias-corrected, and should be used for broad wet/dry planning rather than as a precise village-level prediction. Missing values remain blank.

Monthly forecast humidity is averaged from seasonal model 6-hourly relative-humidity values. Provider coverage can vary; no synthetic values are substituted.

Groundwater depth remains separate from rainfall/humidity. It is displayed only from dated monitoring-well CSV readings imported by the user. This integration does not manufacture future well depths. Import dated CGWB/state monitoring-well observations to build a measured depth trend.

## API route

Authenticated endpoint: `GET /groundwater/climate.json`

Accepts `lat` and `lon`, or a `place` string; if neither is supplied, the user's saved default farm location is used when available. Results include coordinates, monthly history, monthly seasonal outlook, source links, generation time and interpretation notes. Responses are cached in-process for 30 minutes per rounded coordinate pair.

## Deployment

No API key is required for the Open-Meteo endpoints used here. Render must allow outbound HTTPS (port 443). `requests` is already in `requirements.txt`. Redeploy/restart the Flask service after replacing project files.

## Sources

- Open-Meteo Historical Weather API: https://open-meteo.com/en/docs/historical-weather-api
- Open-Meteo Seasonal Forecast API: https://open-meteo.com/en/docs/seasonal-forecast-api
- CGWB groundwater monitoring information: https://cgwb.gov.in/en/ground-water-level-monitoring

---

## V3.7_RELEASE_NOTES.md

# SmartAgro AI V3.7 — Premium Botanical Workspace

## Visual refresh
- Reworked the desktop sidebar into a deep forest-green botanical theme with gold/leaf accents, higher-contrast navigation, classic serif section headings and a consistent icon set.
- Updated dashboard hero imagery to use a locally bundled generated farmland visual (`static/smartagro-hero.png`) rather than relying on a remote hero image.
- Added subtle image drift animation, warm ivory cards, green gradients and responsive crop-result layouts. Existing theme/font controls and route names remain in place.

## Crop intelligence presentation
- Crop Recommendation results now show crop photographs, relative fit score, matched soil/water profile, duration, reasons and a practical pre-planting validation checklist.
- Crop Comparison presents selected crops in photo-led cards while retaining the crop profile values (soil, season, water, duration, temperature and reference rainfall).
- What-If Simulator results now use photo-led cards with scenario fit, input profile and a decision checklist.
- Results remain explicitly described as rule-based indicators, not success probabilities, yield guarantees or profit guarantees. Crop photographs are illustrative, not proof of suitability.

## Groundwater Intelligence
- Added a six-month monthly chart based only on dated, imported groundwater well observations belonging to the signed-in account.
- Months without observations remain blank; readings are not interpolated or invented.
- Rainfall, humidity and six-month future groundwater estimates are clearly marked unavailable until a documented location-aware climate/seasonal forecast and monitoring source is configured. Satellite imagery is not presented as a direct groundwater-depth measurement.

## Deployment and verification
- Existing Flask routes, database tables, authentication/session handling, and Render persistence configuration were retained.
- `python -m py_compile app.py` passed.
- All extracted Jinja templates parsed successfully with Jinja2 3.1.6.
- The project's unittest smoke suite could not be executed in this build environment because Flask is not installed and package installation was unavailable (no network access). Run `pip install -r requirements.txt` and `python -m unittest discover -s tests -v` in the deployment/build environment.

## Groundwater climate integration addendum

V3.7 now includes location-based monthly historical rainfall and relative humidity plus a six-month ECMWF seasonal outlook. See `V3.7_GROUNDWATER_CLIMATE_INTEGRATION.md` for providers, interpretation, limits, and deployment notes. Groundwater depth remains sourced only from imported monitoring-well observations.

---

## V3.7_RESULTS_PERSISTENCE_AND_INTELLIGENCE_FIX.md

# SmartAgro V3.7 — results, charts and session reliability update

## Changes
- Satellite Land Mapping: saved plot boundaries are shown as animated result cards with area, farm link and save timestamp. Boundary geometry is stored in SQLite.
- Groundwater Intelligence: trend window is now the latest 12 months anchored to the latest dated imported observation (or current month when there are none). Missing months remain null/gaps. A visible status explains whether measured points exist or Chart.js failed to load. The misleading error-style paragraph is replaced with a concise data-quality note.
- Crop Recommendation: retains its existing durable SQLite recommendation records and now displays recent saved recommendation history. The model limitation is explained in a collapsible information panel rather than a prominent error banner.
- Crop Comparison and What-If Simulator: each submitted comparison/scenario is saved per account in a new `saved_results` table and recent history is shown. Result cards have staggered entrance and score-bar animations.
- Login/Register: an already authenticated user visiting either route is redirected to the dashboard instead of being prompted to create another account.

## Persistence requirement (important for deployment)
The app persists records in SQLite under `DATA_DIR/smartagro.db` and its Flask signing key under `DATA_DIR/.secret_key`. For a hosted deployment, mount a persistent disk and set `DATA_DIR` to that mount path (for example `/var/data`). Keep the same `SECRET_KEY` across deploys, or preserve the `.secret_key` file on that persistent disk. If a host uses an ephemeral filesystem or changes `DATA_DIR` between deployments, the database/session key can be lost and users may be asked to register/login again. Do not delete the data directory except when intentionally resetting the app.

Example production environment:
- `DATA_DIR=/var/data`
- `SECRET_KEY=<one stable, long random secret>`
- `COOKIE_SECURE=true` when served over HTTPS

## Scope and honest limitations
- Recommendation scores remain transparent rule-based suitability indicators; this patch does not train or add an ML model.
- Crop comparison still shows crop-specific reference profiles; it is not a farm-specific yield or profit model.
- Groundwater depth still requires dated measured well observations. The chart does not fabricate missing months or forecast groundwater depth.
- Satellite boundary storage is implemented; automatic satellite classification/NDVI time-series analysis still requires suitable imagery sources and processing.
- Runtime Flask/browser integration tests were not run in this build environment because Flask is not installed. Python syntax and ZIP integrity are checked.

---

## V3.8.1_UNIFIED_CROP_INTELLIGENCE.md

# SmartAgro V3.8.1 – Unified Crop Intelligence Update

## Implemented in this source archive

- Added a shared rule-based crop suitability engine used by Crop Recommendation and Crop Comparison.
- Added 46 agronomic crop profiles with indicative pH, soil texture, N/P/K target ranges, seasonal rainfall, temperature window, duration, season and water-demand metadata.
- Crop Recommendation ranks the top 8 profiles; Crop Comparison ranks the full available 46-profile set.
- Recommendation and comparison pages show crop names only (no crop photographs), score, season, duration, water demand, N-P-K ranges, rainfall and temperature ranges.
- What-If Simulator now accepts baseline and scenario values separately and displays top-8 score/rank changes.
- Weather Insights uses Open-Meteo geocoding + forecast endpoints, prefers India geocoding results, and displays current conditions and a 7-day forecast. No API key is required. Recommendation and comparison can use saved-farm live temperature when the farmer leaves temperature blank.
- Fertilizer Advisor lists indicative nutrient grades and established Indian product ranges (IFFCO, Coromandel/Gromor, KRIBHCO, RCF, FACT and Zuari). It does not invent live stock or prices.
- Pest Risk gives crop-aware scouting and IPM advice plus biological active-ingredient categories (Azadirachtin, Bt and Beauveria bassiana).

## Configuration

- Weather: no key is required for the Open-Meteo integration. Render must allow outbound HTTPS requests. The farm should have village/district/state saved for automatic location lookup; otherwise enter a location in Weather Insights.
- Mandi / fertilizer dealer live prices and stock: not connected in this update.
- Pesticide brands: deliberately not hard-coded as "best" products. Brand registration, crop-pest label approval and local availability must be checked against the current CIB&RC label and a licensed dealer. The advice prioritizes diagnosis and IPM.

## Agronomic and safety notes

- Suitability values are transparent rule-based screening scores, not a trained ML yield prediction, soil-lab diagnosis or guarantee.
- NPK values are broad indicative target ranges for comparison only, not fertilizer application doses. Use a current soil test and the relevant State Agricultural University / ICAR package of practices for exact rates and timing.
- Pesticide selection must follow current crop-pest label approval, local advisory, PPE, pre-harvest interval and re-entry interval. Do not spray based on an unconfirmed pest identification.

## Verification

- Python syntax compilation passed for app.py.
- ZIP integrity is checked after packaging.
- Full Flask route/client tests could not be run in this build environment because Flask is not installed and package network access is unavailable. Install requirements.txt and run `python -m unittest discover -s tests` in the deployment environment.

---

## V3.8.2_RELEASE_NOTES.md

# SmartAgro V3.8.2 — Farmer-friendly crop recommendation upgrade

## Crop Recommendation and Crop Comparison
- Reworked the shared crop input form to prioritize farm location, optional soil type, season and water availability.
- Soil pH, N, P, K, seasonal rainfall and temperature remain optional and blank values remain unknown (never treated as zero).
- Added a browser GPS action for HTTPS deployments with location permission; saved farm location remains the fallback.
- Live Open-Meteo temperature, humidity, current precipitation and wind are shown as local weather context. Only temperature is automatically used as the temperature input. Current precipitation is not misrepresented as seasonal rainfall.
- Replaced dense crop result tables with responsive, text-only crop cards. No crop or field photographs are shown in recommendation/comparison results.
- Each result includes suitability score, data-confidence label, season, duration, water demand, preferred soil, pH, rainfall and temperature ranges, broad N-P-K reference ranges, reasons and pest scouting focus.
- Added live mandi modal-price lookup from data.gov.in when `DATA_GOV_IN_API_KEY` is configured. Only returned provider observations are displayed; no sample or estimated prices are invented. Matching records include mandi, district, state, arrival date and available min/max prices.
- If market credentials or provider data are unavailable, the app explains the limitation rather than showing a fabricated price.

## Important interpretation
- Suitability is a transparent rule-based screening score, not a trained ML probability, yield prediction or guarantee.
- Data confidence reflects how many optional farm-condition inputs were supplied. A high score with low data confidence must not be treated as a final recommendation.
- N-P-K profile ranges are reference metadata, not fertilizer doses.
- Live market prices depend on data.gov.in key, resource ID, provider coverage and freshness. Configure `DATA_GOV_IN_API_KEY` and verify `MARKET_RESOURCE_ID` in Render.
- GPS requires HTTPS and browser permission. If GPS is denied, enter a village/district/city or save a farm location.

## Verification
- `python -m py_compile app.py` passed in the build environment.
- Full Flask tests could not run because Flask is not installed in the isolated build environment and package downloads are unavailable. Run `python -m unittest discover -s tests -v` after installing `requirements.txt`.

---

## V4.0_NINE_ENGINE_INTELLIGENCE.md

# SmartAgro V4.0 – Nine-engine crop intelligence

## Engine design
1. **Agronomic fit** – existing crop profile ranges for pH, N, P, K and soil texture.
2. **Climate fit** – observed temperature, expected seasonal rainfall and humidity when supplied; weather API current humidity/temperature are filled automatically. Current weather is not mislabelled as seasonal rainfall.
3. **Seasonal fit** – farmer-selected season, or a broad Indian calendar estimate from the current month when omitted. District sowing windows still need local verification.
4. **Water fit** – qualitative crop demand compared with farmer-entered water availability. It is not an irrigation schedule or soil-moisture sensor.
5. **Crop rotation** – optional previous crop family check; saved farm crop history is used when available. This is a first-pass family rule, not a full disease/nutrient rotation model.
6. **Disease pressure** – humidity/rain/temperature scouting-risk proxy, not diagnosis or disease forecast.
7. **Market intelligence** – only actual data.gov.in mandi observations are shown; missing prices remain unavailable and are never fabricated.
8. **Economic scenario** – estimated gross and margin only when farmer supplies expected yield and cultivation cost and an observed mandi price exists. Not a guarantee.
9. **ML classifier** – optional supervised classifier artifact loaded only when it has provenance, license and evaluation metadata. If absent or inputs are incomplete, system explicitly abstains and transparent rule-based fallback remains active.

## Score handling
Each engine contributes only when its evidence is available. Missing inputs are excluded from the weighted mean, never converted to zero. The overall score is a suitability-screening index, not yield prediction, profit guarantee, or probability of success. The ML class probability is a probability of a crop label under the model's training distribution, not a probability that the crop will succeed on a farm.

## Train a real ML model
No trained crop model is bundled because no provenance- and license-verified labelled farm dataset was supplied with the project. Do not train on generated or fabricated rows. Obtain a documented dataset and run:

```bash
python scripts/train_crop_model.py /path/to/crop_records.csv \
  --source "publisher, DOI or dataset URL" \
  --license "dataset license" \
  --region "dataset geography"
```

CSV columns: `ph,n,p,k,rainfall,temp,humidity,crop`. At least 100 labelled records and two crop classes are required. The script creates `models/crop_recommender.joblib`, prints holdout metrics and stores provenance. Validate with independent district/season holdouts and agricultural expert review before enabling the model for real farm decisions. The default app remains on transparent fallback until a valid model is installed.

## Known limitations
- Climate score uses the observations supplied to the app; it does not claim historical climate normals or long-range monsoon forecasts.
- Rotation is family-level and should be expanded with locally validated rotation sequences.
- Disease signal is only a broad weather-linked scouting indicator.
- Market score is not a market forecast; live price is contextual and affects the economic scenario only when yield and cost are supplied.
- The crop profile ranges are screening references, not a state agricultural university package of practices.

---

## V4.0_RELEASE_NOTES.md

# SmartAgro V4.0 – Crop Intelligence upgrade

- Added shared `crop_intelligence.py` engine for crop recommendation, comparison and simulator.
- Added nine inspectable signals: agronomic, climate, seasonal, water, rotation, disease-risk compatibility, market, economic scenario and optional ML.
- Missing inputs are omitted from weighted scoring, and sparse evidence is calibrated toward neutral rather than showing misleading 100/100 results.
- Current weather temperature and humidity populate missing values when live location weather is available.
- Previous crop defaults from saved farm history when available.
- Added optional humidity, previous crop, expected yield and cultivation cost inputs.
- Added per-crop engine evidence and limitations in an expandable result section.
- Added `scripts/train_crop_model.py` for supervised model training from a genuine labelled CSV with source/license provenance and holdout metrics.
- No trained model is shipped: a verified labelled dataset was not part of the uploaded project. The UI explicitly reports transparent fallback until a valid model artifact is installed.
- Existing features and routes retained; no crop photographs introduced in recommendation results.

## Validation
- Python bytecode compilation passed for `app.py`, `crop_intelligence.py` and the training script.
- Standalone engine smoke tests passed.
- Full Flask unit tests could not execute in the build environment because Flask is not installed there. Run `pip install -r requirements.txt` then `python -m unittest discover -s tests -v` after deployment/local setup.

## ML readiness hardening

- Added provenance-required crop model training with data hashing, range checks, duplicate audit, model comparison, cross-validation, holdout metrics, per-class report and confusion matrix.
- Crop ML inference now abstains unless all seven required measured features are present; partial farmer inputs continue to use the transparent agronomic fallback.
- Model metadata must declare the expected feature schema and activation status. Benchmark model outputs are explicitly distinguished from farm-success probabilities.
- No genuine labelled dataset or trained model was present in the uploaded ZIP. A candidate CC0 benchmark dataset and reproducible download/training instructions are documented in `DATASET_AND_ML_GUIDE.md`; regional field validation remains required.

---

## V4.10_TYPOGRAPHY_AND_FEATURE_AUDIT.md

# SmartAgro V4.10 — Typography and Feature Audit

- Expanded font picker to include Manrope, Inter, Nunito, Poppins, Roboto, Lato, Source Sans 3, Montserrat, Open Sans, Noto Sans, Noto Serif and Indic-script Noto Sans families.
- Font selection is stored in browser local storage and applied through the shared font CSS variable to the whole interface.
- High-contrast light theme forces black text across headings, navigation, body copy, tables, forms and result cards. Intentional dark hero/button surfaces retain white text. Night mode keeps light text for contrast.
- Increased default reading size and preserved responsive sizing.
- Added an honest feature-completeness audit documenting major data/model/provider dependencies for groundwater, climate, irrigation, fertilizer, seed selection, rotation, intercropping, pest risk, weed detection, yield, profit, schemes and AI modules.

## Validation

Python syntax and archive integrity checks are required. Browser rendering and remote font availability need deployment/browser testing.

---

## V4.11_VISUAL_DASHBOARD_REDESIGN.md

# SmartAgro V4.11 — Visual Dashboard Redesign

- Reworked the dashboard's photographic visual hierarchy and field-story section.
- Added four original generated farming photographs, split into individual optimized WebP assets: farmer in field, tomato crop, drip irrigation, and farmer using a tablet.
- Replaced broken/empty dashboard photo backgrounds with local assets.
- Added photo-led feature cards for groundwater, weather, and mandi intelligence.
- Added title-relevant photographic mastheads across major modules.
- Added responsive card depth, hover lift, subtle entrance motion, glass/photo overlays, and reduced-motion support.
- No external image host is required for these new photographs. Existing app data, routes, and calculations are unchanged.

Validation: Python syntax compilation and ZIP archive integrity check. Full visual browser QA requires a running Flask environment and is not claimed here.

---

## V4.12_DISTINCT_MODULE_WORKSPACES.md

# SmartAgro V4.12 — Distinct Module Workspaces

- Dashboard composition upgraded into a full-width farm command centre with an immersive field hero, prominent farm metrics and a stronger activity layout.
- Weather Insights styled as a weather command centre with a forecast-led masthead, prominent live condition metrics and a dedicated forecast table treatment.
- Groundwater Intelligence styled as a map-first monitoring workspace with a larger responsive map, well-measurement stat panels and a dedicated trend chart surface.
- Market Prices styled as a market analytics terminal with a dark provider/filter header, high-contrast filters and sticky table headings for scanning mandi observations.
- AI Crop Doctor and Weed Detection styled as image-analysis workspaces with a split upload/analysis composition and stronger photo treatment.
- Climate Risk, irrigation, fertilizer, seed selection, rotation, intercropping, pest risk, yield and profit modules receive distinct visual hierarchy and module-specific mastheads.
- Responsive breakpoints and reduced-motion support retained. Existing routes, data calculations and provider integrations are unchanged.

Validation: Python syntax compilation and ZIP integrity check. Live browser QA requires Flask dependencies and a running configured app; not claimed here.

---

## V4.13_COMPLETE_VISUAL_REDESIGN.md

# SmartAgro V4.13 — Complete 38-Section Visual Redesign

## Visual updates
- Added a local photographic hero image for every one of the 38 registered navigation sections, including Dashboard, farms, groundwater, crop recommendation, AI Crop Doctor, weather, irrigation, fertilizer, seeds, rotation, intercropping, pest and weed tools, yield, profit, market, schemes, climate, insurance, assistant, community, reports, and settings.
- Added 38 section-specific image assets under `static/section-photos/`.
- Increased global typography and control sizing for improved readability.
- Replaced the prior black-text override with a coordinated non-black green palette in light mode, and soft white/green text in night mode. Dark hero and sidebar surfaces retain light text for contrast.
- Redesigned sidebar with a deep-green animated gradient, shimmer effect, glowing active state, smooth hover movement, and animated active rail.
- Added distinct workspace treatments for weather/climate, groundwater/mapping, mandi markets, crop health/weed diagnosis, irrigation, crop planning, finance, and AI assistant pages.
- Added responsive cover sizing and reduced-motion support.

## Scope and validation
- Existing Flask routes, calculations, provider integrations, and database behavior are unchanged.
- `python -m py_compile app.py crop_intelligence.py` passed.
- All 38 local section-photo assets were verified to exist.
- Full live browser testing was not run in this environment; install the dependencies in `requirements.txt` and run the app to verify the rendered pages and mobile behavior.

---

## V4.14_COMPLETE_INTELLIGENCE_UPGRADE.md

# SmartAgro V4.14 — Complete Intelligence Upgrade

## Audit baseline
V4.13 was audited before editing. Its existing Flask application, SQLite database, authentication, farm records, recommendation engine, weather integration, mandi adapter, groundwater CSV import, saved results, camera/gallery workflow, reports, PWA shell and navigation were retained. No route or existing table was intentionally removed.

## Implemented in V4.14

### 1. AI farmer intelligence
- The AI assistant now receives the signed-in farmer's saved profile, farm records, latest saved soil test, pending task count and recent field notes as context.
- The assistant includes the latest six chat turns from the same account for conversational continuity and persists new user/assistant turns in the existing `chat` table.
- The prompt explicitly treats user-entered values as unverified context and prohibits inventing missing measurements, live prices, official alerts, eligibility, pesticide doses or guaranteed yields.
- Added authenticated `/api/farm-intelligence/summary` endpoint for a farmer-scoped summary.

### 2. Soil and crop intelligence
- Added a reusable evidence-aware soil-test summary helper. It displays recorded pH and N-P-K values, identifies missing fields and uses cautious broad pH screening language.
- It deliberately does not infer N-P-K sufficiency or generate fertilizer doses because lab units, extraction method, crop, soil and local recommendations must be known.
- Existing nine-signal crop ranking and district APY history integration were preserved.

### 3. Groundwater and irrigation
- Preserved per-user groundwater observations, CSV import, source/date display, map, monthly trend and climate context.
- Preserved the transparent seasonal irrigation calculator and its abstention for unsupported crops.
- The new farm-intelligence API includes saved farm soil/water/irrigation context without converting rainfall into a claimed groundwater recharge measurement.

### 4. Mandi and profit intelligence
- Added a five-minute success-only cache for mandi provider results to reduce repeat upstream requests and page delays.
- The explicit Retry live provider link bypasses the cache.
- Existing user-entered profit scenario calculations and provider-backed mandi prices were preserved; no synthetic prices or expected returns were added.

### 5. Predictive crop protection
- Preserved AI Crop Doctor and Weed Detection upload/vision integration and existing safe triage prompts.
- Preserved transparent pest/climate screening and model-file requirements. No disease or weed ML capability is claimed without validated model weights and representative regional evaluation data.

### 6. Performance and reliability
- Added SQLite indexes for soil records, groundwater observations and chat history.
- Added browser security headers for MIME sniffing, referrer handling, framing and camera/microphone/geolocation permissions.
- Reused existing weather caching and added mandi caching. No database migration drops or renames existing data.

## Existing dependencies and limitations
- `GROQ_API_KEY` and an accessible configured model are required for hosted AI assistant and vision requests.
- `DATA_GOV_IN_API_KEY`, valid resource access and network connectivity are required for mandi data.
- Verified regional soil lab interpretations, seed/variety catalogue data, SAU/KVK crop packages, CGWB/India-WRIS monitoring access, validated disease/weed/yield model weights and evaluation datasets are not included.
- Seasonal climate forecasting, guaranteed crop diagnosis, automatic groundwater measurement and sensor-connected digital twin are not claimed.

## Validation
- Python source compilation and ZIP integrity checks performed.
- Standalone `farm_intelligence` unit tests cover missing soil data, cautious pH summary and separation of farm area units.
- Full Flask route/browser tests were not executable in the build environment because Flask and the other runtime dependencies were not installed and network package installation was unavailable. Run `pip install -r requirements.txt` then `python -m unittest discover -s tests` in the deployment environment.

---

## V4.15_VISUAL_DESIGN_UPGRADE.md

# SmartAgro V4.15 — Complete Visual Design Upgrade

## Visual changes
- Replaced the prior 38 section photographs with a new set of 36 distinct agricultural photographs plus two relevant reuse cases for provider booking and settings.
- Each section has an explicit image mapping: groundwater uses a traditional well; crop recommendation uses crop fields; AI Crop Doctor uses a farmer photographing a plant; irrigation uses drip irrigation; fertilizer uses field application; seed selection uses seed close-up; pest risk uses an insect/leaf close-up; market prices uses a produce market; storage uses a grain warehouse; digital twin uses monitoring screens; community uses a farmer meeting; assistant uses a farmer with a voice-enabled phone.
- Added section-specific hero proportions, corner treatments and workspace visual identities across all 38 registered navigation sections.
- Retained animated gradient sidebar, shimmer, active navigation rail, hover movement and reduced-motion support.
- Increased typography throughout app and maintained a non-black text palette: green in light mode, pale green/white in night mode, and warm brown in sunrise theme.
- Kept mobile responsive sizing and contrast for text over photographic heroes.

## GitHub-friendly packaging
- Bundled all 38 WebP images into `static/section-photos.zip`.
- Added safe startup extraction in `app.py`; existing `/static/section-photos/section-XX.webp` template URLs continue to work.
- Individual image files are not required in GitHub uploads; commit the single archive instead.

## Validation
- Python syntax compilation passed for app and intelligence modules.
- Photo archive integrity passed and contains exactly 38 images.
- Project archive integrity and file-count check performed.
- Full live browser validation requires installing `requirements.txt` and running the application in its deployment environment.

---

## V4.16_PHOTO_RENDERING_FIX.md

# SmartAgro V4.16 — Photo Rendering Reliability Fix

V4.15 placed section photographs in a CSS custom-property background. Although the photo bundle was present, a CSS-only background can be hidden by other background declarations and does not provide a direct image element to verify in the rendered page.

V4.16 changes every module cover to use an actual `<img>` element with a static URL generated by Flask's `url_for('static', ...)`. The image is layered behind the cover text with `object-fit: cover`, and the green gradient remains as a contrast overlay. Startup extraction now copies and validates each expected photo from the single bundled ZIP and logs any missing images.

The 38 section-to-photo assignments remain in place. This package should be tested on the target deployment after upload; verify the dashboard, Groundwater Intelligence, Crop Recommendation, and AI Crop Doctor covers and check their `/static/section-photos/section-XX.webp` requests return HTTP 200.

---

## V4.17_PHOTOGRAPHY_VISIBILITY_FIX.md

# SmartAgro V4.17 — Photography visibility fix

- Corrected the section-photo stacking order: the image now paints above the cover background, the contrast overlay paints above the image, and heading/copy paint above the overlay.
- Retains the 38 section-specific WebP photographs bundled in `static/section-photos.zip`.
- The shared page shell maps the 38 named modules to their own photo asset, so the image treatment is consistent across the application.
- Mobile sizing and the existing page-specific hero styling are retained.

Validation: archive photo bundle integrity and Python syntax are checked during packaging. A live browser deployment is still required to confirm rendering in the target hosting environment.

---

## V4.18_CARD_PHOTOGRAPHY_UPGRADE.md

# SmartAgro V4.18 — Photo-led cards across all workspaces

## What changed
- Kept the V4.17 shared page-shell photography fix and the 38 section-specific WebP photographs.
- Added real `<img>` photography to individual `.cardx` content cards throughout authenticated SmartAgro workspaces.
- Selects images using card content keywords (for example wells, irrigation, seeds, pests, weather, market prices, storage, harvest, insurance and reports), then uses a deterministic section-aware fallback.
- Uses a per-page image allocation so adjacent cards do not all repeat the same fallback image where the 38-photo library permits distinct choices.
- Images are lazy-loaded, responsive, have descriptive alt text, and fail gracefully without hiding the card's content.
- Preserves card content, form controls, tables, chart canvases, and existing image cards.

## Validation
- Python syntax compilation passed during packaging.
- The photo bundle contains all 38 expected WebP assets.
- A live browser/deployment visual check is still required to verify the appearance with the user's actual data and browser.

---

## V4.19_PHOTO_TYPOGRAPHY_THEMES_UPGRADE.md

# SmartAgro V4.19 — Photo Clarity, Typography & Theme Upgrade

- Fixed the V4.18 photo asset path mismatch: all 38 section photographs are now installed under `static/section-photos/`, matching both module headers and card-image requests.
- Changed photographic display from `cover`/cropping to `contain` so the complete photograph remains visible without trimming its edges. Images retain their natural aspect ratio and scale responsively.
- Added display-font choices for American Captain, High School USA Sans, QUARTZO Bold and Gretoon Highlight. The selected face is used when its licensed font file is installed; otherwise a bold condensed fallback is used.
- Added Ocean, Lavender, Harvest and High Contrast themes alongside Forest, Midnight and Sunrise, with saved selection.
- Added subtle animated agricultural emoji stickers to selected cards; respects reduced-motion preferences.
- Existing application routes, forms, APIs and business logic were preserved.

## Font licensing note
The four requested display fonts are not bundled because no licensed font files were present in the V4.18 archive. Install the corresponding `.woff2` files in `static/fonts/` and register them with `@font-face` to render the exact typefaces on devices that do not already have them installed.

---

## V4.1_INDIA_2026_RELEASE_NOTES.md

# SmartAgro V4.1 — India 2026 Intelligence Upgrade

## Included
- India 2026 source-aware data refresh utility.
- SHA-256 and provenance manifest for imported datasets.
- Karnataka district APY import workflow.
- Soil Health Card CSV import workflow.
- Open-Meteo historical weather archive downloader.
- Agmarknet/data.gov.in current mandi refresh utility with explicit API failure handling.
- Separate Karnataka district-yield ML benchmark trainer with latest-year holdout.
- Data-use, observation-year and validation guidance.

## Preserved
- Existing Flask app and database schema.
- Existing crop recommendation, comparison and what-if pages.
- Nine-engine transparent crop scoring.
- Existing crop ML classifier training pipeline and agronomic fallback.
- Existing weather integration and optional market API integration.

## Important status
- No new trained crop classifier is bundled.
- No 2026 observations are fabricated.
- Karnataka APY catalogue is updated in September 2026, but its reported observation period ends in fiscal year 2024-25.
- The new district yield model requires the genuine APY CSV and is not a farm-level crop suitability model.
- Current mandi refresh requires working data.gov.in API access and a valid key.

## Validation
Python syntax compilation is run on the new scripts. Full Flask integration and external API calls require deployment/runtime dependencies and credentials.

---

## V4.20_WIDE_PHOTOGRAPHY_CARDS.md

# V4.20 — Wide photography cards

- Set section photography covers and photo-led card images to a 2.35:1 frame.
- Use `object-fit: contain` and centered positioning so the complete source photograph remains visible without cropping or distortion.
- Keep frames fluid across desktop and mobile breakpoints.
- Preserve existing application routes, content, image assets, themes, and features.

---

## V4.2_DISTRICT_HISTORY_INTEGRATION.md

# SmartAgro V4.2 — district history context integration

## Farmer-facing changes
- Crop Recommendation accepts an explicit district field for historical record lookup.
- The results show the latest observed district APY year and crop names recorded in that district.
- For a selected season, each recommended crop can show its recent district yield median, interquartile range, observation period and record count.
- The app reads `data/raw/karnataka_apy.csv` (or the configured persistent data directory's `raw/` folder).
- Crop suitability scores are unchanged. District history is not treated as a farm soil measurement, ML suitability probability, individual yield prediction or guarantee.
- If the file is absent, columns are unsupported, the district is ambiguous, or crop/season records do not match, the UI explains the missing context rather than inventing data.

## Data required to activate it
Import the official Karnataka district APY CSV using:

```bash
python scripts/refresh_india_data.py --apy-csv path/to/karnataka_apy.csv
```

The verified catalogue lists 36,064 rows, 12 columns, fiscal years 1997-98 to 2024-25, and yield in kg/ha. Catalogue last updated 15 September 2026; this is not a claim that observations run through 2026.

## Validation
- `app.py` and `district_crop_context.py` pass Python syntax compilation.
- District lookup, village-plus-district matching, seasonal yield statistics, units and missing crop handling are covered by `tests/test_district_crop_context.py`.
- Full Flask route/browser integration tests were not run in this build environment because Flask is not installed here.
- No APY dataset is bundled and no farm-level yield model is claimed as trained.

If Render uses a persistent disk with `DATA_DIR=/var/data`, run the import command in the deployed service environment so the CSV is stored under `/var/data/raw/` and survives deploys. The refresh script now honours `DATA_DIR`.

---

## V4.3_ADMIN_DASHBOARD.md

# SmartAgro V4.3 Admin Dashboard

## Features
- `/admin` administrator-only dashboard.
- Account, farmer, farm, uploaded-file and recommendation counts.
- Latest farmer accounts, uploaded-file metadata and recent authenticated page activity.
- Admin/farmer role management. An administrator cannot change their own role.
- Activity log stores method, path, user and timestamp only; it does not store passwords, form values, query strings or file contents.

## Safely enable the first administrator
1. Register the intended administrator account through the normal registration page.
2. In Render Environment, set `SMARTAGRO_ADMIN_EMAIL` to that exact account email.
3. Deploy/restart. Startup promotes only that matching existing account to `admin`.
4. Remove or change the variable after confirming access if you do not want startup role reconciliation.
5. Open `/admin`.

Public registration always assigns `farmer`; users cannot select their own role.

## Storage
The existing SQLite database, uploads and reports remain under `DATA_DIR`. On Render, mount a persistent disk at `/var/data` and set `DATA_DIR=/var/data`. Back up the disk/database before deploying. This is designed for one web-service instance; use managed PostgreSQL before scaling to multiple instances.

## Validation
Run `python -m unittest discover -s tests` after installing `requirements.txt`. Also test the Render deployment and confirm the admin account is configured. No live deployment or production database was modified by preparing this ZIP.

---

## V4.4_FARMS_AND_SATELLITE_MAPPING_FIX.md

# SmartAgro V4.4 — Farm records and satellite mapping repair

## Included in this build

- Repaired `/farms` so it renders the My Farms page instead of the satellite page and no longer references an undefined `saved` variable.
- Restored farm registration with input validation and ownership-scoped listing.
- Added the missing `POST /farms/<farm_id>/delete` endpoint. A farmer can delete only their own farm; the existing SQLite foreign-key cascade removes its associated plot boundaries.
- Added a dedicated `/satellite-mapping` page, with satellite/street map layers, user-drawn polygon boundaries, GeoJSON persistence in `farm_plots`, and a spherical area estimate in acres.
- Added an explicit limitation notice: boundaries are farmer-drawn estimates, not cadastral surveys or automatic satellite boundary detection.
- Added a smoke-test scenario for farm registration, boundary save and farm deletion.

## Validation

- `python -m py_compile app.py` passes.
- Full Flask tests could not run in this environment because Flask is not installed and package installation is blocked by unavailable network access. Run `pip install -r requirements.txt` and `python -m unittest discover -s tests -v` in the project environment before deployment.

## Deployment notes

- No existing database or production data was modified.
- Existing SQLite `farm_plots` schema is reused.
- Leaflet, Leaflet Draw, OpenStreetMap and Esri satellite tiles are loaded from external services and require browser internet access.

---

## V4.4_REMAINING_MODULES.md

# SmartAgro V4.4 — remaining intelligence modules

## Implemented in this source update

- **Smart Irrigation** (`/irrigation`): crop-specific indicative seasonal water ranges, effective-rainfall adjustment, irrigation-method efficiency assumptions, area conversion and estimated seasonal gross/net water volumes. It refuses unsupported crop names rather than inventing a demand value.
- **Live Market Prices** (`/market-prices`): fetches up to the first 1,000 provider records from the configured data.gov.in Agmarknet resource, filters by state/district/commodity, and displays provider arrival date, market, min/max/modal price. No sample prices are generated. A valid API key, resource access and network are required.
- **District Crop History** (`/district-history`): farmer-facing view over the imported Karnataka district APY CSV, with latest observation year and crops recorded in that year.
- **Crop Growing Locations** (`/crop-locations`): lists districts with recent APY observations for an exact crop/season, with historical median yield and record period. This indicates past cultivation and is not a present-day suitability guarantee.
- **Weather Insights** (`/weather`): existing Open-Meteo geocoding/current-weather/forecast integration retained; forecast table now shows up to seven days. Internet access and provider availability are required.

## Data and interpretation boundaries

- Karnataka APY is not bundled. Import the authentic source CSV with `python scripts/refresh_india_data.py --apy-csv path/to/karnataka_apy.csv`; the application reads `DATA_DIR/raw/karnataka_apy.csv` (or project `data/raw/`). The imported data's observation years must be shown as supplied; catalogue update dates are not observation years.
- The market page only shows actual API records. The first page is capped at 1,000 observations; it is not a complete statewide market census. Set `DATA_GOV_IN_API_KEY` and verify `MARKET_RESOURCE_ID` and API activation.
- Seasonal crop-water ranges are indicative FAO planning values. Effective rainfall is simplified as 80% of farmer-entered seasonal rainfall; application efficiency assumptions are 90% drip, 75% sprinkler and 60% surface/flood. These are planning assumptions, not a measured farm water balance or irrigation schedule. For field decisions use local ETo/Kc, crop stage, soil moisture, soil infiltration and verified rainfall.
- Weather values are gridded forecast estimates, not on-farm weather-station measurements.
- Crop-location results are historical district APY observations. They do not imply a guarantee of suitability or future yield.

## Sources and references

- FAO, *Crop Water Needs*, seasonal crop water ranges and ETc = ETo × Kc methodology: https://www.fao.org/4/s2022e/s2022e02.htm and https://www.fao.org/4/s2022e/s2022e07.htm
- Agmarknet daily mandi resource: https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi
- Karnataka APY catalogue and import instructions: see `INDIA_2026_DATA_AND_ML_GUIDE.md` and `V4.2_DISTRICT_HISTORY_INTEGRATION.md`.
- Open-Meteo forecast API: https://open-meteo.com/en/docs

## Validation status

Python syntax compilation and pure calculation/district-location unit tests should be run with `python -m unittest tests.test_irrigation_engine tests.test_district_crop_context`. Flask route/browser tests require installing `requirements.txt` first. No production database, external API key, live Render service or official APY file was modified by this source update.

---

## V4.5_RELEASE_NOTES.md


# SmartAgro V4.5 — Intelligence cards and saved results

## Included in this upgrade

- Reworked crop recommendation results into responsive, animated, photo-led cards with suitability meters, season/confidence chips, farm facts, evidence details and mandi observation context.
- Crop images are loaded only from exact-name assets in `static/crop-images/`. Missing crop photographs are explicitly marked as pending; the app does not substitute an unrelated crop image.
- Crop recommendation submissions are now stored in the existing `recommendations` and `saved_results` tables for the signed-in farmer.
- Added a Saved Results page with account-scoped listing and deletion. One farmer cannot view or delete another farmer's saved analysis.
- Added reduced-motion support and mobile-specific card layouts.

## Existing integrations retained

The V4.4 Flask + SQLite application, login/registration, farm ownership, farmer-drawn satellite plot mapping, groundwater observation import, Open-Meteo weather, nine-engine crop suitability screening, optional data.gov.in mandi lookup, schemes directory, irrigation, crop plans, and optional ML model contracts remain in place.

## Data and integration boundaries

- Crop suitability remains a transparent agronomic screening score, not a yield prediction or guarantee.
- Current weather and mandi data depend on external network/provider availability. Missing data is not fabricated.
- Groundwater depth is displayed only from imported observations with source/date; Bhuvan/India-WRIS links do not imply a verified live groundwater feed.
- Satellite plot boundaries are farmer-drawn area estimates, not cadastral surveys.
- Disease/weed/yield ML functions require compatible trained and validated model files; no fake model weights are included.
- To display real crop photographs on result cards, add licensed, correctly identified image files named with the crop slug (for example `rice.jpg`) to `static/crop-images/`. The exact crop-photo library remains empty in this archive.

## Validation

- `python -m py_compile app.py` passes.
- Irrigation engine unit tests pass.
- Full Flask route/smoke tests could not run in this environment because Flask is not installed. Install `requirements.txt`, then run `python -m unittest discover -s tests -v` in the deployment or development environment.

---

## V4.6_RELEASE_NOTES.md

# SmartAgro V4.6 — Smart Farming Suite Upgrade

## Delivered in this package

### Satellite Land Mapping
- Expanded the map to a wide, near-full-screen responsive workspace (up to 850px high).
- Added place-name search for villages, towns, districts, landmarks and PIN-code queries through OpenStreetMap Nominatim.
- Added GPS centering, satellite/street layers, scale display and saved farm boundary overlays.
- Existing polygon area calculation and account-owned boundary persistence are retained.
- Map search and tile imagery require internet access. Boundaries remain user-drawn estimates, not cadastral surveys.

### Crop Recommendation, weather and mandi data
- Extended Open-Meteo response to include daily precipitation and seven-day rainfall total.
- Recommendation cards display current conditions and seven-day forecast rainfall, without confusing short-term forecast with seasonal rainfall.
- Mandi quote status is explicit on every crop card. The app does not create synthetic prices.
- `DATA_GOV_IN_API_KEY` is required for live data.gov.in Agmarknet observations. Provider coverage, commodity names and arrival dates vary. The API key must be set in the hosting provider's secret environment and the resource must be enabled for that key.

### Crop-specific AI images
- Added authenticated `/api/ai-crop-image/<crop-slug>` endpoint.
- Uses the exact crop catalogue name in a botanically specific image prompt and caches generated PNGs in `static/crop-images/`.
- Result cards offer on-demand generation for each recommended crop. A cached exact-crop image is reused.
- Configure `OPENAI_API_KEY` and optionally `OPENAI_IMAGE_MODEL` (default `gpt-image-1`). Image generation is a billable external service. It is not active until the key is configured. No unrelated stock image is substituted.

### Functional module workspaces
- AI Crop Doctor: plant photo upload, vision-model analysis, confidence/uncertainty and safe non-chemical triage. Requires `GROQ_API_KEY` and a vision-capable `GROQ_VISION_MODEL`.
- Weed Detection: image-based weed triage using the configured vision model; no unsupported herbicide dosage recommendations.
- Crop Health Journal: creates account-owned journal entries and shows recent entries.
- Climate and Climate Risk: location-based current weather + seven-day rainfall and a clearly labelled short-term dryness screening indicator (not a drought declaration).
- Seed Selection: variety-selection checks by crop, season, soil and water regime; directs farmers to local SAU/KVK releases rather than inventing seed brands.
- Crop Rotation: rotation screening and management checks.
- Intercropping: known pair guidance and explicit warning for unvalidated crop pairs.
- Yield Prediction: transparent user-entered baseline/scenario calculator; it is not labelled as ML prediction.
- Profit Calculator: gross revenue, net return and break-even price from user-entered yield, price and cost.
- Government Schemes and Crop Insurance: farmer-context checklist and official portals; no false eligibility or approval claims.
- Storage Management: illustrative storage-loss scenario, explicitly not a measured loss forecast.
- Harvest Planner: indicative date window from sowing date and duration.
- Digital Twin: saved farm monitoring snapshot; not represented as a sensor-connected physics model.
- AI Farming Assistant: Groq chat completion when configured.
- Each completed workspace submission is saved to the farmer's Saved Results.
- Existing Smart Irrigation, Fertilizer Advisor, Pest Risk, Weather Insights, Market Prices, District Crop History and Crop Growing Locations routes are retained.

## Environment configuration

Add these to the hosting service's environment (do not commit secrets):

```dotenv
DATA_GOV_IN_API_KEY=your_data_gov_in_key
MARKET_RESOURCE_ID=9ef84268-d588-465a-a308-a864a43d0070
OPENAI_API_KEY=your_openai_api_key
OPENAI_IMAGE_MODEL=gpt-image-1
GROQ_API_KEY=your_groq_api_key
GROQ_VISION_MODEL=your_supported_vision_model
```

Open-Meteo weather does not require an API key. Browser GPS requires user permission and HTTPS. Nominatim and map tiles require internet connectivity and are subject to their providers' usage policies.

## Validation

- `python -m py_compile app.py crop_catalog.py crop_intelligence.py district_crop_context.py irrigation_engine.py` passes.
- `python -m unittest discover -s tests -p 'test_irrigation_engine.py' -v`: 4 tests pass.
- Full Flask route/template tests could not be executed in this build environment because Flask/Werkzeug are not installed and package network access is unavailable. Run the complete test suite after installing `requirements.txt` in the deployment environment.

## Important limitations

- No live API keys are embedded in this archive.
- Crop-specific AI images are generated on demand only after configuring the OpenAI Images API key; generation incurs provider charges.
- Live mandi prices depend on data.gov.in key/resource access and current market reporting. If unavailable, the interface explains why rather than fabricating a quote.
- AI Crop Doctor and Weed Detection depend on a compatible vision model and are triage aids, not laboratory diagnosis or pesticide prescriptions.
- ML yield/disease/weed model weights are not invented or bundled. The yield workspace currently performs transparent scenario arithmetic.
- Climate risk is a short-term screening signal from current conditions and seven-day forecast, not an official drought classification.

---

## V4.7_RELEASE_NOTES.md

# SmartAgro V4.7 — UI and Functional Reliability Fixes

## Changes in this revision

### Saved Results and workspace output
- Replaced raw JSON output in the Saved Results page with readable report cards.
- Crop recommendation/comparison records show crop names, suitability scores, season, duration, water demand and reasons when those fields exist in the saved payload.
- Other saved results show human-readable labels and values, including list-style recommendations.
- Workspace submissions now display labelled result sections instead of a raw JSON block.
- Added account-scoped persistence for Crop Comparison submissions; existing delete ownership checks remain in place.

### Crop comparison and seasons
- Added explicit crop selection checkboxes to Crop Comparison. Farmers can select two or more crops for a focused comparison, or leave all unchecked to see the top-ranked options.
- Season choices now explain the Indian seasonal mapping: Kharif (monsoon/rainy), Rabi (winter), and Zaid (summer), while retaining the canonical values used by the scoring engine.
- Selected crop names are checked against the built-in crop catalogue before ranking.

### AI Crop Doctor / Weed Detection
- Added a selected-image preview and a gallery/camera selection control.
- Added the mobile rear-camera capture hint via the native file input capture attribute. Browser/device behavior varies; desktop users can still choose a file.

### AI crop image API diagnostics
- Added clearer handling for authentication, permission, quota/rate-limit, invalid-request, timeout and network failures.
- Provider diagnostic text is returned separately from the user-facing explanation, with server-side logging. API keys are never returned.

### Mandi price diagnostics
- Added distinct user-facing messages for invalid/unauthorised API keys, missing resource IDs, rate limits, provider timeouts and network failures.
- Live prices continue to come only from data.gov.in provider observations. No synthetic or estimated live prices are generated.

## Validation
- Python syntax compilation passed for `app.py`, `crop_catalog.py`, `crop_intelligence.py`, `district_crop_context.py`, and `irrigation_engine.py`.
- All four standalone irrigation-engine unit tests passed.
- Full Flask application tests could not run in the build environment because Flask is not installed. Install `requirements.txt` and run `python -m unittest discover -s tests -v` before deployment.

## Configuration remains external
- AI crop images require a valid `OPENAI_API_KEY`, supported `OPENAI_IMAGE_MODEL`, model permissions and available billing/quota.
- AI Crop Doctor / Weed Detection require `GROQ_API_KEY` and a vision-capable `GROQ_VISION_MODEL`.
- Live mandi prices require `DATA_GOV_IN_API_KEY`, an accessible Agmarknet resource and outbound HTTPS from the host.
- This code update does not create or embed API credentials or trained disease-classification weights.

---

## V4.8_RELEASE_NOTES.md

# SmartAgro V4.8.0 — Full-app UI/UX design system

## Included
- Dedicated global stylesheet applied through the shared Flask page shell, so all existing modules receive a consistent design language.
- Refined sidebar, searchable module navigation, sticky page header, module hero banners, cards, forms, tables, alerts, upload controls and mobile navigation.
- Responsive desktop/tablet/mobile layouts and clearer keyboard focus states.
- Styling for the existing default, night and sunrise theme switch; existing font selector and Kannada font support remain in place.
- Existing Flask routes, templates, database schema and business logic are preserved.

## Design direction
- Default: agricultural green with calm neutral surfaces and restrained depth.
- Night: dark forest surfaces with readable text and controls.
- Sunrise: warm earth-tone palette.

## Validation
Python syntax compilation and ZIP integrity are checked. Browser screenshots and end-to-end tests still require running the app with its dependencies and configured services.

---

## V4.8_UI_UX_DESIGN_SYSTEM.md

# SmartAgro V4.8.0 — Full-app UI/UX design system

## Included
- Dedicated global stylesheet applied through the shared Flask page shell, so all existing modules receive a consistent design language.
- Refined sidebar, searchable module navigation, sticky page header, module hero banners, cards, forms, tables, alerts, upload controls and mobile navigation.
- Responsive desktop/tablet/mobile layouts and clearer keyboard focus states.
- Styling for the existing default, night and sunrise theme switch; existing font selector and Kannada font support remain in place.
- Existing Flask routes, templates, database schema and business logic are preserved.

## Design direction
- Default: agricultural green with calm neutral surfaces and restrained depth.
- Night: dark forest surfaces with readable text and controls.
- Sunrise: warm earth-tone palette.

## Validation
Python syntax compilation and ZIP integrity are checked. Browser screenshots and end-to-end tests still require running the app with its dependencies and configured services.

---

## V4.9_FARMER_INTELLIGENCE_AND_ACCESSIBILITY.md

# SmartAgro V4.9 — Farmer intelligence, voice and accessibility

## Implemented
- Groundwater dashboard now includes a measured-data snapshot, distinct well count, average depth, latest reading and comparison against the previous reading from the same mapped well. Existing twelve-month measured trend chart and six-month rainfall and humidity outlook remain.
- Climate Risk now shows seven-day maximum temperatures, rain probabilities, rainfall totals, threshold alerts and field actions.
- AI Crop Doctor and Weed Detection support gallery upload and a separate live-camera capture flow. Camera images are passed to the existing vision-analysis service.
- AI Farming Assistant supports selectable Indian-language responses, simple answer structure, browser voice input and read-aloud output where device voices are available.
- Mandi lookup makes one bounded retry after a timeout and offers a manual retry link. It does not invent prices.
- Typography is larger, headings are stronger, body text has higher contrast and controls have larger touch targets.

## Important limitations
- Camera use requires HTTPS or localhost and user permission.
- Speech recognition and Indian-language speech voices depend on browser, operating system and installed speech services.
- Groundwater comparisons are only valid for the same well and comparable measurement methods. Rainfall is not a direct aquifer recharge measurement.
- Climate alerts use a seven-day weather forecast and screening thresholds. They are not seasonal predictions, official warnings or crop-loss probabilities.
- Crop, fertilizer, seed, rotation, intercropping, pest, yield, profit and scheme advice still depends on local validated datasets and field measurements. The app must not represent illustrative calculations as guaranteed agronomic predictions.
- Mandi prices remain dependent on the external provider and its reporting coverage.
