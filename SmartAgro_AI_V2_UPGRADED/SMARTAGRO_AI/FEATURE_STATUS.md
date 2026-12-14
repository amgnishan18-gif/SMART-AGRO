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
| Irrigation | Implemented | Simplified volume estimate |
| Fertilizer advisor | Screening only | Does not prescribe dosage |
| Pest risk | Screening only | Generic weather heuristic |
| Harvest planner | Implemented | Date arithmetic estimate |
| Profit calculator | Implemented | Depends on user-entered assumptions |
| AI farming assistant | Conditional | Groq key and network required |
| Weather insights | Conditional | OpenWeather key and network required |
| Crop Doctor | Image upload + optional inference | Uses `models/disease_model.joblib` when a compatible validated classifier is supplied; abstains below 65%; no model weights bundled |
| Weed detection | Not connected | Trained validated model absent |
| Yield prediction | Scenario estimator + optional ML inference | Uses `models/yield_model.joblib` when supplied; transparent scenario estimate otherwise; regional training data still required |
| Seed selection | Planning records | Verified regional catalogue absent |
| Crop rotation | Planning records | Agronomic review still needed |
| Intercropping | Planning records | Local compatibility validation needed |
| Market prices | Provider adapter implemented | data.gov.in resource adapter; requires `DATA_GOV_IN_API_KEY`, valid resource ID and network access |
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
