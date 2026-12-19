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
