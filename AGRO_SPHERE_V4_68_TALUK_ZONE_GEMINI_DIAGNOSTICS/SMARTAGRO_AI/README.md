> Latest update: AGRO SPHERE V4.52 adds the supplied official logo, matching PWA icons, six-second mobile/desktop cinematic MP4 intros, and a shared crop-image workflow for Seed Selection, Crop Rotation and Intercropping. See `V4.52_AGRO_SPHERE_BRANDING_AND_CROP_IMAGE_FIX.md`.

> Crop-image generation uses the same Cloudflare Workers AI FLUX.1 Schnell endpoint as Crop Recommendation. Configure `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` in the hosting environment.

> Latest update: SmartAgro V4.46 replaces the anonymous Pollinations image service with authenticated Cloudflare Workers AI FLUX.1 Schnell, retaining exact-crop image caching and shared crop-image routes. See `V4.46_CLOUDFLARE_IMAGE_GENERATION.md`.

# SmartAgro AI — upgraded starter release

A Flask + SQLite agriculture planning application. The supplied V4.30 archive was upgraded in place; this is **not** a React/FastAPI application. Current project version: **V4.61**.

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

See `V4.48_RELEASE_NOTES.md` for the latest mandi API filter and theme-picker fixes.

## Included working modules (V4.48)

- Farmer registration/login, password hashing, sessions and CSRF-protected forms.
- Farm profiles, soil records and crop recommendations using transparent agronomic screening.
- Crop comparison and what-if simulation.
- Unified Weather & Climate page: current conditions, seven-day forecast, six-month historical patterns and seasonal outlook, plus smart irrigation and fertilizer advisory.
- Seed selection, crop rotation and intercropping.
- AI Crop Doctor and AI Farming Assistant when Groq credentials and network access are configured.
- Market prices with state/district/APMC/commodity/variety/grade/date filters; detailed Central and Karnataka farmer scheme catalogue; PMFBY/RWBCIS crop-insurance guidance with Karnataka Samrakshane enrolment and claim links; satellite land mapping and groundwater information.
- Community posts, reports, PWA shell, offline fallback and English/Kannada navigation.
- Crop-specific images remain available inside recommendation cards where verified assets are installed.

### Sections retired in V4.21

The following sections have been removed from the sidebar, mobile navigation, dashboard shortcuts, standalone routes and module processing: Yield Prediction, Profit Calculator, District Crop History, Crop Growing Locations, Storage Management, Harvest Planner, Farm Calendar, Digital Twin and Crop Photo Library. Existing database records are retained; the upgrade does not delete farmer data. The separate district-history and historical-yield panels have also been removed from crop recommendation results.

## Feature limits and evidence requirements

Crop suitability outputs are screening aids, not guarantees. Seed variety recommendations require a verified local release catalogue. Soil decisions need actual soil-test values. Weather advice depends on provider freshness and cannot replace field soil-moisture checks. Market prices depend on live provider availability. Disease diagnosis from a photograph is preliminary and should be confirmed by field inspection or a local KVK/agriculture officer.

## Environment and deployment

See `.env.example`. Keep secrets out of source control. `GROQ_API_KEY` and `WEATHER_API_KEY` are optional integrations; OpenStreetMap location lookup and Open-Meteo weather do not require API keys. `DATA_GOV_IN_API_KEY` is required for live mandi observations. The market filter adapter uses lowercase data.gov.in field filter names and a local district/common-commodity fallback for selected states.

For Render: build with `pip install -r requirements.txt` and start with `gunicorn app:app`. The `/healthz` endpoint returns HTTP 200 only when the app can execute a database probe; configure it as the service health-check path if desired. **Mount a persistent disk** (for example at `/var/data`) and set `DATA_DIR=/var/data` in the Render service environment. Also set a long random `SECRET_KEY` and `COOKIE_SECURE=true` behind HTTPS. The app now stores its SQLite database, uploads, reports and fallback session-signing key under `DATA_DIR`; it also migrates an existing root-level `smartagro.db`, uploads and reports into that directory on first startup when the destination is empty. Without a persistent disk, the hosting provider may erase local files during redeploys/restarts, so saved records cannot be guaranteed. For multiple app instances or higher traffic, use managed PostgreSQL instead of SQLite. Add backups, rate limiting, monitoring and a proper administrator provisioning workflow before public deployment.


## Newly integrated intelligence modules

- **Government schemes:** curated Indian central and Karnataka scheme catalogue with official portal links and search. Eligibility is checked by the issuing department, not inferred by this app.
- **Satellite land mapping:** satellite/street basemap, manual polygon drawing, area calculation and saved GeoJSON plot boundaries. It is not cadastral auto-detection or a legal survey.
- **Groundwater intelligence:** rainfall volume and user-assumed recharge/runoff screening with CGWB and India-WRIS links. It is not a measured aquifer model.
- **Crop disease screening:** upload workflow with optional `models/disease_model.joblib` inference; low-confidence predictions abstain. No trained model weights are bundled.
- **Yield prediction:** optional `models/yield_model.joblib`; otherwise a clearly labelled scenario estimate. See `scripts/train_yield_model.py`.
- **Live mandi prices:** data.gov.in adapter. Set `DATA_GOV_IN_API_KEY` in `.env`; `MARKET_RESOURCE_ID` can override the default Agmarknet resource.

See `FEATURE_STATUS.md`, `DATASET_AND_ML_GUIDE.md`, `models/README.md` and `V3.5_RELEASE_NOTES.md` for setup and model contracts.


## Advanced model setup

### AI Crop Doctor model
- Crop Doctor: provide a validated `models/disease_model.joblib` using the same 224×224 RGB flattened input contract.

### Render environment variables
- `SECRET_KEY` — stable, long random secret for Flask sessions. The app creates a persistent fallback key in `DATA_DIR` if this is omitted, but explicitly setting it is recommended.
- `DATA_DIR` — persistent writable directory; on Render mount a disk at `/var/data` and set `DATA_DIR=/var/data`.
- `COOKIE_SECURE=true` — enable secure session cookies when the site uses HTTPS.
- `GROQ_API_KEY` — AI Farming Assistant.
- `WEATHER_API_KEY` — primary WeatherAPI.com current conditions and seven-day forecast; Open-Meteo is the automatic fallback.
- Location lookup — OpenStreetMap Nominatim for forward/reverse geocoding; no Google Maps API key is used.
- `DATA_GOV_IN_API_KEY` — Live Market Prices.
- `MARKET_RESOURCE_ID` — optional override for the data.gov.in resource identifier.

Never commit `.env` or publish API keys. Add secrets in Render → Environment. API keys do not replace trained image/yield models.

## Location-aware farm intelligence

GPS/address-aware satellite land mapping, current weather lookup, historical and seasonal climate context, district-default mandi search and groundwater location mapping remain available. Nearby-service listings and booking workflows were removed in V4.33.

### Render environment variables

- `SECRET_KEY` — set a long random secret.
- `WEATHER_API_KEY` — WeatherAPI.com primary weather provider; Open-Meteo fallback.
- OpenStreetMap Nominatim — forward/reverse geocoding; no API key.
- NASA POWER is used as a fallback for historical daily rainfall and humidity when the Open-Meteo archive is unavailable.
- `DATA_GOV_IN_API_KEY` — data.gov.in API key for mandi observations.
- `MARKET_RESOURCE_ID` — optional resource ID override; default is the current configured mandi resource.
- `GROQ_API_KEY` — optional assistant integration.

GPS requires HTTPS (localhost is supported), device location services and browser permission. No Google Maps API key is needed. WeatherAPI is optional; Open-Meteo works without a key. Weather, climate, mandi data and address geocoding require outbound HTTPS/DNS access. No groundwater depth or crop diagnosis is fabricated when a verified data source/model is unavailable.

### V3.1 Crop Doctor and groundwater setup

For the optional AI image-screening path, add `GROQ_API_KEY` and set `GROQ_VISION_MODEL=qwen/qwen3.8-27b` (or another currently supported vision model available to your account). The app first uses `models/disease_model.joblib` if installed; otherwise it calls the vision endpoint. AI visual screening is not a validated disease classifier and must not be treated as a confirmed diagnosis or pesticide prescription. Groq's currently documented vision model IDs and availability can change; verify your account's model access before production use.

Groundwater observation import is available at Groundwater Intelligence. CSV header example:

```csv
latitude,longitude,depth_m,observation_date,well_name,source
12.9716,77.5946,8.4,2026-11-15,Example observation point,CGWB dataset name and release date
```

Only import authentic measurements with a traceable source. V3.1 plots imported observations but does not automatically download official CGWB/India-WRIS readings. A verified live government feed/API and its permitted access credentials are still required for unattended automatic updates.



## V3.2 interface and live intelligence update

- Added three selectable appearance presets (forest, night and sunrise), subtle page/card motion, responsive photo banners and reduced-motion accessibility support. The chosen theme is stored in the browser.
- Weather and climate are now presented together in one workspace. Current weather and the short forecast are distinct from historical reanalysis and seasonal model tendencies; none is a calibrated farm-loss probability.
- Market Prices are displayed inside the SmartAgro page. Live mandi records still require a valid `DATA_GOV_IN_API_KEY`, correct `MARKET_RESOURCE_ID`, and outbound network access from the host. The interface filters the returned provider dataset; it does not fabricate missing prices or claim complete nationwide coverage. No sample prices are invented and the page does not send the farmer to the Agmarknet website.
- Photo banners use remote Unsplash image URLs and therefore require internet access in the user's browser.

## V3.3 — Commercial dashboard and visual intelligence

- Dashboard includes a farm activity chart driven by the signed-in user's saved farm, task, recommendation and saved-result counts.
- Added image-led agriculture panels and subtle hover/page motion, with the existing theme presets and reduced-motion accessibility behavior retained.
- Market Prices now includes an in-app modal-price comparison chart built strictly from returned data.gov.in observations. It does not create placeholder or sample market prices. Configure `DATA_GOV_IN_API_KEY` and verify `MARKET_RESOURCE_ID`; availability, freshness and market coverage depend on the provider.
- Climate Risk now displays a three-day min/max temperature chart and an embedded location map alongside its existing Open-Meteo threshold screening. It remains a short-range weather screening aid, not a seasonal climate forecast or crop-disease diagnosis.
- Charts use Chart.js; the climate map uses Leaflet and OpenStreetMap tiles. These browser assets require internet access. Agriculture photos are remotely loaded from Unsplash and may be unavailable if the image host blocks requests.
- Live market charts are only rendered when the provider returns valid modal prices. Weather chart/map are only rendered after a successful forecast lookup. No live provider credentials or data are bundled.


## Crop photography in recommendation cards

Verified crop-specific photographs are used inside recommendation cards when available. The separate photo-library browsing page has been retired in V4.21.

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

## V4.4 weather and market services

Weather & Climate and Market Prices remain available. Provider freshness, API access and local coverage affect results; unavailable values are not fabricated.

## V4.5 animated intelligence cards and saved results

See `V4.5_RELEASE_NOTES.md`. Crop recommendation submissions are saved to the farmer's account and can be reviewed/deleted from **Saved Results**. Result cards use exact crop-slug photographs from `static/crop-images/`; missing images are labelled pending rather than replaced with unrelated photos.

## V4.6 Smart Farming Suite

See `V4.6_RELEASE_NOTES.md` for the map search/size upgrade, weather forecast improvements, crop-specific AI image generation, functional farming workspaces and required provider configuration. Add `OPENAI_API_KEY` for on-demand AI crop photographs and `DATA_GOV_IN_API_KEY` for live Agmarknet observations. Groq chat/vision keys are required for AI Crop Doctor and the AI Farming Assistant. No API secrets are included in the ZIP.


## Karnataka verified extension evidence (V4.24)

- District KVK head/contact entries are bundled from the ICAR Telephone Directory 2026. Districts with more than one KVK show all listed offices; the farmer is asked to confirm which office serves their taluk.
- University evidence is explicitly separated by type: UAS Bengaluru released varieties, UAS Dharwad breeder-seed production examples, and UAS Raichur PPV&FRA registrations. These are not treated as guaranteed village-specific seed recommendations or current stock.
- `.github/workflows/refresh-karnataka-agri-sources.yml` checks the official ICAR/UAS source pages monthly. Changed publications are archived and placed in a review queue before recommendations are updated. This avoids turning unverified web text into unsafe seed or input advice.
- The initial evidence snapshot is bundled, so the app still works when an institutional website is temporarily unavailable.

See `V4.24_OFFICIAL_AGRI_DATA_PIPELINE.md` for source provenance and refresh behaviour.


## V4.26 Karnataka location routing correction

See `V4.26_KVK_LOCATION_ROUTING_FIX.md`. District aliases are normalised consistently, and Doddaballapur/Doddaballapura can recover Bengaluru Rural routing from taluk or village when GPS has not supplied a district. Exact KVK taluk coverage still requires confirmation.


## V4.27 Karnataka university routing

University jurisdiction now follows Karnataka Act 37 of 2025, including UAS Mandya's separate five-district jurisdiction. University variety evidence is filtered by the mapped university to prevent cross-university records being presented as local evidence. See `V4.27_KARNATAKA_UNIVERSITY_ROUTING_AND_EVIDENCE_FIX.md`.

## V4.29 GPS / university / KVK routing correction
The Crop Recommendation form now accepts district and taluk explicitly and attempts a cautious reverse-geocode of GPS coordinates when district data is missing. The literal `GPS location` placeholder is never used as a district. Geocoder-derived boundaries are labelled as estimates and require farmer/KVK confirmation. See `V4.29_GPS_UNIVERSITY_KVK_ROUTING_FIX.md` for validation and limitations.


## V4.34

- Restored AgriRent as a standalone machine-rental marketplace. One owner can publish multiple machines, upload up to six gallery photos per listing, edit/pause listings, and handle booking requests. Farmers can search, compare and request machinery by date and quantity.

## V4.33 integrated-module status API

`GET /api/platform/modules` returns a JSON inventory of the retained farmer-module groups and whether their Flask routes are registered. This is a route-level integration check only: it does not certify live provider connectivity, API credentials, trained-model availability, or current external data. `/healthz` remains the database/deployment probe.


## V4.33 module cleanup
See `V4.33_RELEASE_NOTES.md` for removed modules and the unified Weather & Climate workspace.

### Automatic AI crop photographs (V4.36)

Set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` in the hosting environment. Crop recommendation cards and crop-name previews use the shared exact-crop image endpoint when no verified local image exists; generated images are cached and reused. The provider is Cloudflare Workers AI FLUX.1 Schnell. See `V4.46_CLOUDFLARE_IMAGE_GENERATION.md`.


## V4.41 hybrid location and weather integration

See `V4.41_HYBRID_GPS_WEATHER_UPGRADE.md`. `WEATHER_API_KEY` is optional: WeatherAPI.com is used when configured, otherwise Open-Meteo provides keyless weather. OpenStreetMap Nominatim handles forward/reverse geocoding; no Google Maps API key is used. NASA POWER provides historical climate fallback.

## V4.44 – Mandi filters and farmer-facing clarity

- Market Prices now offers the full India state/UT selector and cascading official-data filters for district, commodity, APMC market, variety and grade (where the source reports a grade).
- Mandi API requests apply the selected geographic/commodity filters at the data.gov.in API, use a longer read timeout, and cache successful results per filter combination.
- Only official provider observations are displayed; there is no estimated or fabricated market price fallback. A working `DATA_GOV_IN_API_KEY` and access to the configured data.gov.in resource are required for live results.
- Crop recommendation cards are text-first and do not request AI-generated crop images, avoiding provider rate-limit banners and unrelated image failures.
- Crop Insurance begins with a plain-language explanation and a three-step farmer path, followed by coverage, premium, eligibility, documents, application and crop-loss reporting details.
- Government scheme cards retain official scheme/application destinations; where a scheme has no single direct online form, the page explains the correct bank/CSC/department route rather than pretending a generic directory is an application form.


## V4.45 – Market, crop image, schemes and fertilizer repair (retained)

- Market Prices no longer makes an unfiltered national request on initial page load. Select a state and submit to fetch official records; filter-options API failures return a safe JSON response instead of crashing the filter UI. Market fetch exceptions are logged and converted to a visible notice.
- Crop image generation is now provided by authenticated Cloudflare Workers AI FLUX.1 Schnell. Configure `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`; successful exact-crop images are cached under `static/crop-images` and reused.
- Crop recommendation cards include an explicit Generate crop photo action; agronomic recommendation content remains available when image generation fails.
- Government scheme cards have redesigned visual hierarchy and apply-specific labels. Direct application links are used only for known routes; schemes without a public universal online form are clearly labelled as official service/application guidance rather than falsely labelled as direct application.
- Fertilizer learning catalogue has additional nutrient and bio-input entries and local illustrative fertilizer-pack SVGs. These are clearly marked illustrative, not manufacturer packaging.
- Added 15 published price reference lines: government-supported Urea and DAP references and TNAU local-market snapshots dated 29 Sep 2026. These are reference prices, not live dealer quotations; local MRP, stock and P&K prices can vary.
- No database schema, login, farmer records, farm records, crop recommendation scoring or unrelated modules were intentionally changed.
- `python -m py_compile app.py` passed; all Jinja template fragments parsed successfully. Full Flask integration and live provider tests were not possible in this environment because Flask is not installed and no live Render access is available.


## V4.46 – Cloudflare FLUX image generation

All crop-photo generation calls in the application use the shared Cloudflare Workers AI FLUX.1 Schnell service. Set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` in Render. Generated photos are saved to `DATA_DIR/crop-images` so a Render persistent disk can retain them across restarts. The free Workers AI allowance is 10,000 Neurons per day; image capacity depends on model settings and usage. See `V4.46_CLOUDFLARE_IMAGE_GENERATION.md`.


## V4.54 public administrative dashboard

Open `/public-admin` for the public read-only AGRO SPHERE platform overview. `/public-review` remains an alias. The protected administrator dashboard remains at `/admin`. See `V4.54_PUBLIC_PLATFORM_ADMIN_DASHBOARD.md`.


## V4.61 Google-grounded agricultural fallback
See `V4.61_GOOGLE_GROUNDED_AGRI_INTELLIGENCE.md`. Configure `GEMINI_API_KEY` in Render to enable Google Search-grounded research when matching official university crop recommendation records are unavailable.


## V4.62 India official agricultural source network
See `V4.62_INDIA_OFFICIAL_AGRI_SOURCE_NETWORK.md`. The app now targets ICAR-listed agricultural universities by state during official-first Google Search grounding.


## V4.63 National Evidence Registry
See `V4.63_NATIONAL_EVIDENCE_REGISTRY.md`. Use `python scripts/validate_official_crop_registry.py` before adding any manually verified official recommendation.

## V4.64 detailed farm-fit crop recommendations
See `V4.64_DETAILED_FARM_FIT_CROP_RECOMMENDATIONS.md`. Crop Recommendation now captures soil depth, irrigation source and field drainage in addition to the existing soil, season, water and climate inputs, and displays the submitted farm context beside the ranked screening results. These extra factors are passed to official-first grounded research but are not given fabricated numeric weights. Exact-location official recommendations still require a manually verified registry record; Gemini Search fallback requires `GEMINI_API_KEY` or `GOOGLE_API_KEY`.


## V4.67 — Automatic climate and India location selectors
See `V4.67_AUTOMATIC_CLIMATE_LOCATION_AND_EXPLANATIONS.md`.
