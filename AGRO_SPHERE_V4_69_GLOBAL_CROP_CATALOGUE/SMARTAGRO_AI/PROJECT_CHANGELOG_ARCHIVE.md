# AGRO SPHERE historical release notes


---

# V4.24_RELEASE_NOTES.md

# SmartAgro V4.24 — Official Karnataka Agriculture Evidence Pipeline

## Implemented
- Bundled 33 district-level Karnataka KVK contact entries from ICAR Telephone Directory 2026 (pp. 179–180), including multiple KVKs in districts where the directory lists more than one.
- Added 57 UAS Bengaluru varieties/hybrids listed as released during 2016–17 to 2025–26.
- Added UAS Dharwad seed-farm breeder-seed evidence for soybean, groundnut, Bengal gram, wheat and rabi sorghum.
- Added 15 UAS Raichur PPV&FRA registered variety records with registration numbers and grant dates.
- Exposed district KVK contacts and university evidence in crop recommendation, seed selection, crop rotation, intercropping, climate and pest-risk workspaces, and AI assistant context.
- Added a monthly GitHub Actions refresh for official ICAR and university publications. Official PDFs/pages are fetched from an allow-list, validated, hashed and archived.
- When a source changes, extracted text is added to a review queue. Recommendation data is not silently changed from unreviewed web text.
- Preserves fallback bundled evidence when an official source is unavailable.

## Important interpretation
- A KVK directory match is district-level routing, not proof of the assigned village/taluk jurisdiction. If multiple KVKs exist in a district, all are shown and farmers are asked to confirm their taluk coverage.
- UAS Bengaluru records are university-listed released varieties/hybrids; local suitability and certified seed stock must still be confirmed.
- UAS Dharwad records are breeder-seed production evidence, not a current stock list.
- UAS Raichur records are PPV&FRA registrations, not automatic agronomic recommendations.
- No village-level seed recommendation is fabricated when the required local package-of-practices or field evidence is missing.

## Sources
- ICAR Telephone Directory 2026: https://www.icar.gov.in/sites/default/files/Circulars/ICAR-Telephone-Directory-2026-1.pdf
- UAS Bengaluru release list: https://www.uasbangalore.edu.in/wp-content/uploads/2026/08/List-of-Crop-Varieties-10-years-E.pdf
- UAS Dharwad Seed Farms: https://uasd.edu/en/seed-farms/
- UAS Raichur PPV&FRA registrations: https://uasraichur.karnataka.gov.in/365/ipr-cell-and-abi-unit/kn
- ICAR-ATARI Zone XI: https://www.ataribengaluru.org/

## Refresh
The workflow `.github/workflows/refresh-karnataka-agri-sources.yml` runs monthly and can also be started manually from GitHub Actions. It requires the repository's normal GitHub Actions `contents: write` permission. Render itself does not need a separate cron job.


---

# V4.25_SINGLE_PHOTO_CARD_UPGRADE.md

# SmartAgro V4.25 — Single Photo Card Upgrade

## Changes
- Replaced all previous section-photo assets with a newly generated agricultural photography set.
- Every active workspace page has one topic-matched cover photograph.
- Standardized cover image crops to 1.23:1 landscape ratio at 738 × 600 pixels.
- Changed each section header to a clean two-column photo-card layout: one image and one text area.
- Removed the V4.18 script that automatically injected additional photographs into every `.cardx` content card.
- Removed the previous multi-photo card styling.
- Kept the existing page navigation, backend routes, farmer records, KVK/UAS evidence features, and the nine previously removed sections unchanged.

## Photo mapping
The 29 active page-cover images are mapped to their existing page titles. Nine additional image files remain as fallback assets for the existing 38-file startup bundle. All old photo files are overwritten in both the photo directory and the startup bundle.

## Notes
The generated photographs are illustrative interface imagery, not evidence of actual field conditions, crop diagnosis, or official university trials.


---

# V4.26_KVK_LOCATION_ROUTING_FIX.md

# SmartAgro V4.26 — Karnataka location routing correction

## Fixed
- Normalize legacy Karnataka district spellings before matching official KVK contacts.
- Resolve Bengaluru Rural when the district field is blank or GPS-only and the supplied taluk/village is Doddaballapur/Doddaballapura.
- Route Doddaballapur(a) to the Bengaluru Rural KVK directory record and UAS Bengaluru extension context.
- Preserve all KVK contacts when multiple KVKs are listed for a district.
- Improve the contact note so district-level directory matches are not represented as confirmed village jurisdiction.

## Validation
- Added regression tests for GPS-only + Doddaballapura taluk, village-only Doddaballapur, Bagalkote spelling and existing alias/contact cases.
- KVK and official-source tests pass.
- Full app test collection still requires installing project dependencies (Flask is not installed in the packaging environment).

## Important
This is a routing correction, not a claim that every taluk jurisdiction has been mapped. The ICAR directory is district-level evidence. Exact village service coverage must be confirmed with the KVK.


---

# V4.27_FERTILIZER_SEED_UPGRADE_NOTES.md

# SmartAgro V4.27 — Fertilizer Advisor & Seed Selection Upgrade

## Fertilizer Advisor
- Replaced the static crop nutrient table with filterable input-discovery cards.
- Filters: crop, product category, growth stage, observed target/issue and text search.
- Categories: fertilizers, micronutrients, pesticides, bio-chemical / biological inputs.
- Cards show product/active-ingredient name, category, crop fit, target, intended use, how it acts and usage/safety notes, plus a relevant field photograph.
- Added biofertilizer, microbial bio-control, botanical and conventional crop-protection examples.
- No unsupported pesticide dose is generated. Chemical crop-protection use must match the current CIB&RC crop-pest label. Nutrient quantities remain soil-test/local-package dependent.
- No live inventory, price or brand endorsement is claimed.

## Seed Selection
- Added field-fit screening score for crop × season × soil × water × drainage.
- Added taluk, sowing month, duration, drainage, previous crop, disease history, purpose and seed-class inputs.
- Output explains each factor, flags mismatches and gives a practical seed purchase checklist.
- Does not fabricate a variety name: exact variety shortlist needs a verified current crop × taluk × season release/advisory match and local seed availability confirmation.
- Added Karnataka seed standards and ICAR KVK directory references.

## Validation
- Python syntax compilation passed for all 7 Python modules.
- `tests/test_farmer_decision_engine.py`: 8 passed.
- Full Flask/browser deployment test was not run in this environment.


---

# V4.27_HYBRID_CATALOGUE_NOTES.md

# SmartAgro V4.27 — Hybrid Agricultural Product Catalogue

This patch upgrades the existing `/fertilizer` page without replacing existing SmartAgro modules.

## Added
- Hybrid product discovery section on Fertilizer & Crop Input Advisor.
- Actual manufacturer pack photographs for Atulya Potash PMB Bio-Fertilizer and ADHUNIK TOP Fungicide.
- Manufacturer-listed prices, pack information, active ingredient/formulation, product purpose and direct manufacturer store links.
- Crop, growth-stage and product-category matching for the curated listings.
- Explicit distinction between manufacturer crop claims and verified pesticide registration.
- Safety notice requiring current CIB&RC crop–pest label verification before pesticide use.

## Data provenance and limitations
- Price snapshots are from Adhunik Crop Care's online catalogue, checked 20 Dec 2026. Prices, pack variants, delivery and availability may change; the linked seller page is authoritative at checkout.
- Atulya Potash details and product photograph: https://adhunikcropcare.com/products/msrem894blmt and https://adhunikcropcare.com/uploads/product/90.jpg
- ADHUNIK TOP listing: https://adhunikcropcare.com/products (manufacturer product catalogue); pack photograph: https://adhunikcropcare.com/uploads/product/67.jpg
- A manufacturer's crop list is not proof of a registered disease claim. ADHUNIK TOP is shown as a product discovery result only; do not apply it to rice fungal disease unless the current CIB&RC approved label specifically lists the crop and target disease.
- Retail prices are snapshots, not a live price API. This release does not claim live inventory sync, dealer geolocation, or verified local stock.
- Existing routes, seed-selection work, database and other project files are retained from the supplied V4.27 archive.


---

# V4.27_KARNATAKA_UNIVERSITY_ROUTING_AND_EVIDENCE_FIX.md

# SmartAgro V4.27 — Karnataka University Jurisdiction & Evidence Routing

## Corrections
- Replaced incomplete/legacy university district checks with the statutory territorial mapping in Karnataka Act 37 of 2025, effective 24 April 2025.
- Added the separate UAS Mandya jurisdiction under Section 3(2C): Mandya, Hassan, Mysuru, Chamarajanagar and Kodagu.
- Correctly routes all 31 Karnataka districts across UAS Bengaluru (6), UAS Dharwad (7), UAS Raichur (7), KSNUAHS Shivamogga (6) and UAS Mandya (5).
- University-specific seed/release/trial evidence is now filtered by the routed university. Bengaluru trial/release evidence cannot be displayed as evidence from UAS Mandya, KSNUAHS, UAS Dharwad or UAS Raichur.
- Seed decision text now distinguishes a missing bundled record from evidence that no suitable variety exists.
- Added the Karnataka Legislature bill/Act source link to the visible official source registry.

## Verification
- 13 Karnataka knowledge/routing tests pass, including all 31 district-to-university assignments, Doddaballapur recovery, district aliases, contact lookup, and cross-university evidence isolation.
- Python compilation, Jinja template parsing, and ZIP integrity are checked during packaging.
- Full application test suite cannot be run in the packaging environment if Flask is not installed; do not interpret unit tests as live Render verification.

## Statutory source
- Karnataka Legislature, The Universities of Agricultural Sciences (Amendment) Bill, 2025 (as passed): https://kla.kar.nic.in/council/house/bills/155/19.pdf
- Karnataka Act No. 37 of 2025, published 24 April 2025: https://prsindia.org/files/bills_acts/acts_states/karnataka/2010/2010KR10.pdf

## Important limitations
- Statutory university jurisdiction is not the same as a KVK's exact village/taluk service area.
- The app only shows variety evidence actually bundled for a university and crop. Missing evidence is reported as a data gap, not as proof that no suitable variety exists.
- A university release, breeder-seed record or PPV&FRA registration does not establish current certified seed stock or village-level suitability.
- A complete field recommendation still requires local package-of-practices data, sowing window, soil test, water availability and current pest/weather information.


---

# V4.28_FARMER_OUTPUT_AND_MACHINE_GALLERY_FIX.md

# SmartAgro V4.28 — Farmer-facing output and AgriRent gallery fixes

## Fertilizer Advisor
- Removed generic field/plant photographs from fertilizer and crop-input discovery cards.
- Where an actual manufacturer pack image is unavailable, the page now shows a clear product-reference placeholder rather than a misleading plant photograph.
- Retail product discovery no longer hides all price listings because the selected growth stage does not exactly match the catalogue metadata.
- Listed pack prices remain dated snapshots, not live market prices; crop-fit and label checks remain explicit.

## Seed Selection and result presentation
- Repairs malformed legacy Seed Selection context fields that were stored as lists of internal field names instead of structured farm/soil/language guidance.
- Keeps saved farm context, soil-test guidance and farmer-language guidance in structured form so farmer-facing labels and values can render.

## AgriRent / service listings
- Provider registration accepts up to 8 machine photographs from the device gallery (JPG, PNG, WEBP).
- Selected images preview before submission.
- Photos are stored under the configured persistent uploads directory and displayed in provider listings.
- Adds a safe additive SQLite migration for the provider photo list; existing provider and booking records are retained.

## Validation
- `app.py` passes Python syntax compilation.
- Full pytest suite could not be run in this build environment because Flask is not installed (`ModuleNotFoundError: flask`). Install `requirements.txt` before deployment and run the suite.
- Live browser, remote seller price, and Render deployment checks have not been performed.


---

# V4.29_GPS_UNIVERSITY_KVK_ROUTING_FIX.md

# SmartAgro V4.29 — GPS to University / KVK Routing Fix

## Fixed
- Crop Recommendation now accepts an explicit district and taluk, in addition to the existing village/city field and GPS button.
- When GPS coordinates are submitted without a saved or manually entered district, the server attempts a reverse-geocoding lookup through OpenStreetMap Nominatim and extracts Karnataka administrative place names.
- The literal placeholder `GPS location` is no longer treated as a district name.
- Reverse-geocoded district/taluk values are labelled as estimates and the farmer is asked to confirm them; the app does not claim that a map boundary proves exact KVK village jurisdiction.
- If GPS reverse geocoding fails or does not identify Karnataka, the page displays a clear message asking for district and taluk rather than silently presenting an unresolved routing result.
- Existing saved farm district/taluk values take precedence over geocoder hints; explicitly entered district/taluk values take precedence over saved values.

## Validation
- `python -m py_compile app.py karnataka_agri_knowledge.py` passes.
- `python -m pytest -q tests/test_karnataka_agri_knowledge.py` passes: 14 tests.
- Full application test suite and browser verification were not run because Flask is not installed in the packaging environment. Install `requirements.txt` before running the app/test suite.

## Important limitations
- Reverse geocoding depends on outbound HTTPS access to OpenStreetMap Nominatim. If unavailable, manual district/taluk entry remains available.
- Reverse-geocoded administrative labels can differ from official revenue boundaries. Confirm the district/taluk with the farmer and the KVK.
- A district-level KVK directory match does not establish exact village/taluk service jurisdiction.


---

# V4.30_FERTILIZER_RELEVANCE_AND_CATALOGUE_FIX.md

# SmartAgro V4.30 – Fertilizer Advisor relevance fix

## Changes
- Retail/manufacturer discovery listings now require the selected crop to appear in the listing's crop-fit metadata.
- The catalogue search box now also filters retail listings by product name, brand, ingredient, and purpose.
- Removed the unsupported fixed “price checked” date and clarified that prices and stock are not live-verified by SmartAgro.
- Clarified the empty state so farmers are not encouraged to use unrelated-crop products.
- Kept the label-verification warning: seller/manufacturer crop information is not a substitute for the current approved CIB&RC crop–pest label.

## Verification
- `python -m py_compile app.py` passed.
- 31 tests passed across the five test modules that do not require importing the Flask app.
- Full pytest collection and live Flask route tests could not run in this environment because Flask is not installed and package installation is blocked by unavailable network/DNS. Do not treat this as a full application test.

## Deployment note
This archive is a source update. It has not been deployed to the Render service. Install dependencies from `requirements.txt`, run the full test suite, then deploy through the connected Render project.


---

# V4.31_RELEASE_NOTES.md

# SmartAgro V4.31 — decision quality and deployment readiness

## Baseline

Built directly on the supplied `SMARTAGRO_V4_30_FERTILIZER_RELEVANCE_FIX.zip`. Existing Flask routes, farmer records, Karnataka KVK/university evidence, fertilizer crop-fit filtering, AgriRent gallery and satellite/groundwater modules are retained.

## Changes

- Irrigation estimator now rejects invalid effective-rainfall fractions rather than allowing negative or inflated water balances.
- Irrigation estimator now rejects unknown irrigation methods instead of silently treating them as surface irrigation.
- Added common input aliases for paddy rice, corn, finger millet, peanut and sugar cane, plus full irrigation-method labels.
- Irrigation result source note now reports the actual effective-rainfall fraction used in the calculation.
- Added `/healthz`, a minimal Render-friendly probe that checks database reachability and returns version/status only. It does not disclose environment variables, paths, or credentials.
- Updated README release identity and deployment guidance.

## Verification

- Python compilation passed for application, modules, scripts and tests.
- Pure decision-engine, irrigation and farm-intelligence tests passed in the available environment.
- Full Flask route tests remain unverified in this environment because Flask is not installed and package installation cannot reach PyPI (DNS/network unavailable). Install dependencies with `python -m pip install -r requirements.txt`, then run `python -m unittest discover -s tests -v` in an environment with network/package access.

## Deployment

This is a source archive, not a live deployment. Deploy using the existing Render service and preserve its `DATA_DIR`, `SECRET_KEY`, persistent disk and environment variables. Set the health-check path to `/healthz` if your Render configuration supports it.


---

# V4.32_RELEASE_NOTES.md

# SmartAgro V4.32 — integrated module visibility

## Baseline

Built from the V4.31 archive, which itself was based on the user-supplied V4.30 fertilizer-relevance fix. Existing farmer workflows and records are retained.

## Changes

- Added `GET /api/platform/modules`, a machine-readable inventory for the seven requested module groups: crop planning; fertilizer/crop health; GPS/university/KVK; weather/irrigation/groundwater/satellite; AgriRent/bookings; market/schemes/services; and accounts/saved results.
- The endpoint reports registered Flask route availability only. It deliberately does not claim that optional external providers, API credentials, trained ML models or live data feeds are operational.
- Updated the application version and README to V4.32.

## Verification

- `python -m compileall -q .` passed.
- 21 tests covering irrigation, farm intelligence, Karnataka routing and farmer decision logic passed.
- Flask-dependent route tests could not be collected in this environment because Flask is not installed. Install `requirements.txt` and run `python -m pytest -q` before deployment.

## Deployment

This is a source archive, not a live deployment. Preserve the existing Render environment variables, persistent disk and database. Configure `/healthz` as the deployment health check.


---

# V4.33_RELEASE_NOTES.md

# SmartAgro V4.33 – module cleanup and unified weather/climate

## Removed
- Nearby Services, provider registration, machine-photo listing, customer booking and provider booking-management routes and screens.
- Pest Risk screening route and its decision-engine helper.
- Weed Detection workspace and weed-model training script.
- Crop Health Journal workspace and journal-specific database schema creation.

## Unified
- Replaced separate Weather Insights and Climate navigation with one **Weather & Climate** page.
- The combined page presents current conditions and the 7-day forecast alongside the previous six completed months of historical rainfall/humidity and a six-month seasonal model outlook.
- Explanatory text distinguishes short-term weather from longer-term climate patterns. Seasonal output is labelled as a model tendency, not a village-level guarantee.
- Groundwater's existing climate-data endpoint remains available for its groundwater page and is reused by the combined weather/climate page.

## Notes
- Existing deployed SQLite databases may retain old unused tables; V4.33 no longer creates or queries the retired feature tables. No user data is destructively dropped during startup.
- External Open-Meteo archive/seasonal data requires outbound network access.


---

# V4.34_AGRIRENT_UPGRADE.md

# SmartAgro AI V4.34 — AgriRent Marketplace Upgrade

AgriRent is restored as a standalone marketplace module. It does not restore Nearby Services or unrelated provider-service workflows.

## Owner capabilities
- One authenticated owner can publish and manage multiple independent machine listings.
- Listing details include category, title, brand/model/year, condition, description, price unit (hour/day/acre/job), security deposit, operator, delivery, fuel terms and location.
- Upload up to six gallery images per machine from a phone or computer. Images are validated with Pillow, EXIF orientation is corrected, and images are re-encoded to WebP. Owners can add photos later, edit details, pause/reactivate listings, and remove photos.

## Farmer capabilities
- Search by machine keyword, category and district/taluk/village; sort by latest or rental price.
- View photo cards, owner name, machine details, rental price, deposit, operator and delivery indicators.
- Request a booking for a date range and quantity. The system calculates an indicative amount and prevents new requests when another pending/accepted request overlaps.
- Track outgoing requests and cancel pending requests; owners can accept or decline incoming requests, then mark accepted rentals as completed. Contact numbers are revealed only after acceptance.

## Visuals
- Added four generated sample machinery photos for tractor, combine harvester, rotavator and sprayer cards. These are illustrative category images only. Owner-uploaded machine photographs take precedence and should be used to represent the actual listed machine.

## Important limitations
- Booking requests are not payment transactions; no payment gateway, escrow, identity verification, insurance, e-signature or dispute-resolution workflow is included. Owners and renters must confirm final charges, delivery, fuel, operator and handover terms directly.
- The displayed amount is an estimate based on the listing's selected rate unit. For hourly, per-acre and per-job rates, the renter-entered quantity is used; for daily rates, the number of inclusive calendar days in the selected date range is used.
- Listings are visible to authenticated users only. Contact details are not exposed on public listing cards.


---

# V4.34_RELEASE_NOTES.md

# SmartAgro AI V4.34 Release Notes

## AgriRent marketplace
- Restored AgriRent as a standalone section in the main navigation.
- Supports multiple machinery listings under one owner account.
- Owners can upload up to six gallery images per machine from mobile gallery or desktop (5 MB per image; request-size limit raised to support multi-image uploads), add more images later, remove photos, edit listing details, pause/reactivate listings, and archive listings without deleting booking history.
- Machine details include category, brand, model, year, condition, description, hourly/daily/per-acre/per-job pricing, deposit, operator, delivery, fuel terms, and village/taluk/district.
- Farmers can search by keyword, category and location, sort by rental price, and send date-based booking requests.
- Booking requests include estimated rental totals, overlap checks, owner accept/decline, renter cancellation while pending, contact visibility after acceptance, and completion marking.
- Added responsive machinery cards and four generated illustrative machinery photographs (tractor, combine harvester, rotavator and sprayer). Actual owner-uploaded photos take precedence.

See `V4.34_AGRIRENT_UPGRADE.md` for capability details and limitations.


---

# V4.35_RELEASE_NOTES.md

# SMARTAGRO V4.35 Reliability Repair

## Repairs in this build

- Removed quota-dependent "Generate AI image" actions from crop recommendation cards. Cards now clearly state when an exact verified crop photograph is not installed; no broken retry action is shown.
- Increased successful weather response caching to one hour and stale weather fallback to seven days.
- Added a 15-minute upstream cooldown after Open-Meteo HTTP 429 responses. The app no longer blindly retries rate-limited weather requests.
- Groundwater historical climate and seasonal outlook requests are now independent. A seasonal-provider outage no longer hides available historical climate data, and vice versa.
- Increased groundwater climate cache lifetime to 12 hours and return cached climate data with a stale warning when providers are temporarily unavailable.
- Changed the satellite map's initial fallback view to a broad Karnataka view rather than an inaccurate district-level point.
- Prevented groundwater well markers from overriding an explicitly selected GPS/search location when choosing the initial map view.

## Important limitations

- Live weather and climate still require the hosting server to have outbound HTTPS access and the upstream Open-Meteo service to be available. If there is no prior cache, the app must show an honest unavailable message rather than invent weather.
- Crop photos are exact only when a verified local image for that crop exists in `static/crop-images/`. This build intentionally removes quota-dependent image generation from the recommendation-card workflow.
- Groundwater depth is only displayed from uploaded/recorded well measurements. Satellite imagery and rainfall are not represented as direct groundwater-depth measurements.
- Browser GPS requires user permission and a secure HTTPS origin. Address search requires network access and a functioning geocoder.
- The Python source compiles successfully. The automated test suite could not be collected in this environment because Flask is not installed here; install `requirements.txt` before running pytest.

## Deployment

1. Replace the existing project with this folder.
2. Install dependencies using `pip install -r requirements.txt`.
3. Configure the required environment variables from `.env.example`.
4. Deploy on HTTPS.
5. Run `python -m pytest -q` in the deployment/build environment.


---

# V4.35_RELIABILITY_REPAIR.md

# SMARTAGRO V4.35 Reliability Repair

## Repairs in this build

- Removed quota-dependent "Generate AI image" actions from crop recommendation cards. Cards now clearly state when an exact verified crop photograph is not installed; no broken retry action is shown.
- Increased successful weather response caching to one hour and stale weather fallback to seven days.
- Added a 15-minute upstream cooldown after Open-Meteo HTTP 429 responses. The app no longer blindly retries rate-limited weather requests.
- Groundwater historical climate and seasonal outlook requests are now independent. A seasonal-provider outage no longer hides available historical climate data, and vice versa.
- Increased groundwater climate cache lifetime to 12 hours and return cached climate data with a stale warning when providers are temporarily unavailable.
- Changed the satellite map's initial fallback view to a broad Karnataka view rather than an inaccurate district-level point.
- Prevented groundwater well markers from overriding an explicitly selected GPS/search location when choosing the initial map view.

## Important limitations

- Live weather and climate still require the hosting server to have outbound HTTPS access and the upstream Open-Meteo service to be available. If there is no prior cache, the app must show an honest unavailable message rather than invent weather.
- Crop photos are exact only when a verified local image for that crop exists in `static/crop-images/`. This build intentionally removes quota-dependent image generation from the recommendation-card workflow.
- Groundwater depth is only displayed from uploaded/recorded well measurements. Satellite imagery and rainfall are not represented as direct groundwater-depth measurements.
- Browser GPS requires user permission and a secure HTTPS origin. Address search requires network access and a functioning geocoder.
- The Python source compiles successfully. The automated test suite could not be collected in this environment because Flask is not installed here; install `requirements.txt` before running pytest.

## Deployment

1. Replace the existing project with this folder.
2. Install dependencies using `pip install -r requirements.txt`.
3. Configure the required environment variables from `.env.example`.
4. Deploy on HTTPS.
5. Run `python -m pytest -q` in the deployment/build environment.


---

# V4.36_AI_CROP_IMAGE_RESTORATION.md

# SMARTAGRO V4.36 — Automatic AI Crop Image Restoration

- Restored AI crop image generation and made it automatic through one shared crop-image resolver.
- Crop recommendation cards now request an exact crop-name image automatically when no exact local photo exists.
- Existing verified local crop photographs take precedence; generated images are cached per crop in `static/crop-images/<crop>-ai.png` and reused across visits/modules.
- Existing crop-name previews in crop-related forms use the same resolver. Other crop-aware components can use `<img data-crop-image="Rice">` to receive the same automatic behaviour.
- Added a single-flight generation lock, image validation, atomic cache writes, per-crop failure backoff, and a 15-minute global cooldown after HTTP 429 to avoid repeatedly exhausting the image quota.
- Retained `/api/ai-crop-image/<slug>` for backwards compatibility; it shares the same cache and generator.

## Configuration

Set `OPENAI_API_KEY` in the hosting provider's secret/environment settings and set `OPENAI_IMAGE_MODEL` to an image model available to that API project (default `gpt-image-1`). Never commit the API key to GitHub. Image generation incurs provider charges and is subject to account quota. If no key is configured or the provider is unavailable, the interface keeps a neutral fallback and reports the service state rather than showing a broken image.

## Important behaviour

- The app automatically attempts generation when a crop image is first requested; farmers do not need to press a retry button.
- Generated images are illustrative crop photographs, not proof of field conditions, crop diagnosis, or variety identity.
- A 429 response triggers a cooldown rather than repeated calls. Once the cooldown expires, later image requests can retry.
- Previously generated images continue to work without contacting the provider.


---

# V4.36_RELEASE_NOTES.md

# SMARTAGRO V4.36 Release Notes

Restores automatic AI crop-image generation throughout crop-aware areas of the application.

- One shared crop-image API checks exact local photos, then generates a crop-specific image automatically when absent.
- Generated images are cached per crop and reused across pages and sessions.
- Recommendation cards and crop-name previews automatically load the crop photograph.
- Any crop-aware card/container can opt in with `data-crop-name="Crop Name"`; any image can opt in with `data-crop-image="Crop Name"`.
- Added generation concurrency control, PNG validation, atomic writes, per-crop backoff and a global 15-minute cooldown after provider HTTP 429.
- Retained the authenticated legacy AI image route, now backed by the same shared cache.

Configure `OPENAI_API_KEY` and `OPENAI_IMAGE_MODEL` as hosting secrets. AI image generation is a paid, quota-limited provider operation. Generated photographs are illustrative and are not diagnostic evidence.


---

# V4.37_AGRO_SPHERE_BRANDING_AND_RESPONSIVE_INTRO.md

# V4.37 — Agro Sphere branding and responsive cinematic intro

- Added the supplied farmer-with-smartphone illustration as the standalone Agro Sphere application logo.
- Updated the sidebar brand lockup and PWA install icons to use the supplied logo.
- Added a separate, hand-drawn SVG cinematic intro scene. The app logo is deliberately not used inside the intro animation.
- The intro uses the same scene and timing on desktop and mobile, with responsive framing and a Skip intro control.
- The intro is shown once per browser tab session; reduced-motion users skip it automatically.
- No application data, routes, or farming modules were intentionally changed.

The intro is implemented as an in-app responsive animation rather than a fixed-size video file, so it can adapt cleanly to both portrait and widescreen layouts.


---

# V4.38_MOBILE_SLIDE_IN_NAVIGATION.md

# V4.38 — Mobile slide-in navigation drawer

- Replaced the mobile bottom navigation bar with a left-side off-canvas navigation drawer.
- The drawer opens from the existing hamburger control in the page header and overlays the page content.
- Added a dimmed backdrop; tapping it closes the drawer.
- Selecting a navigation link closes the drawer; Escape also closes it and restores focus to the hamburger control.
- The drawer has its own vertical scrolling and respects mobile safe-area insets.
- Desktop navigation and its collapse behaviour remain unchanged.
- The V4.37 Agro Sphere logo and responsive cinematic intro are retained.


---

# V4.40_AGRO_SPHERE_LOGO_AND_RESPONSIVE_VIDEO_INTRO.md

# V4.40 — Agro Sphere supplied logo and responsive video intro

- Replaced the application brand logo with the supplied farmer-with-smartphone illustration.
- Updated the 192px and 512px PWA icons to match the supplied logo.
- Replaced the previous SVG intro scene with the supplied animated farm-sunrise GIF converted to MP4.
- Added a dedicated 1920×1200 (16:10) desktop intro video.
- Added a dedicated 1080×1920 (9:16) mobile intro video, using a portrait composition that keeps the full landscape animation visible.
- The intro remains muted, autoplaying, inline on mobile, and retains the Skip intro control and existing once-per-tab behavior.
- No routes, database tables, farming modules, or business logic were intentionally changed.


---

# V4.41_HYBRID_GPS_WEATHER_UPGRADE.md

# V4.41 — Hybrid GPS, Geocoding & Weather Reliability (Google-free configuration)

- Browser Geolocation API obtains GPS coordinates with the farmer’s permission; HTTPS is required except on localhost.
- OpenStreetMap Nominatim is the only forward/reverse geocoder. No Google Maps API, Google billing account or Google API key is required.
- Leaflet and OpenStreetMap tiles remain the map display layer.
- WeatherAPI.com is an optional primary weather provider when `WEATHER_API_KEY` is configured; Open-Meteo is the automatic fallback and works without an API key.
- NASA POWER remains the historical-climate fallback.
- Existing weather cache and clearly marked stale-cache behavior are retained. Provider identity is attached to weather results.
- Existing SQLite schema, user accounts, farms, routes and feature modules are unchanged by this location-provider patch.

## Deployment configuration

No Google Maps environment variable is used. `WEATHER_API_KEY` is optional; omit it to use Open-Meteo directly. Keep existing `DATA_DIR`, `SECRET_KEY`, Groq and market settings unchanged.

## Usage notes

Nominatim is a community service with a usage policy and rate limits. Cache geocoding results, avoid repeated autocomplete requests, and use manual village/taluk/district entry when lookup is unavailable. Browser GPS is separate from map tiles and geocoding: GPS can still return coordinates even if reverse geocoding is temporarily unavailable.

## Validation

Run `python -m py_compile app.py` and the existing test suite. Live provider calls require outbound network access; do not report live service success until tested in the deployed environment.


---

# V4.42_GOVERNMENT_STYLE_FARMER_PORTALS.md

# SmartAgro AI V4.42 – Government-style farmer information pages

This update redesigns only the Market Prices, Government Schemes and Crop Insurance pages in the V4.41 Google-Maps-free project.

## Market Prices
- Replaced the promotional/input-cost advice panel with a compact public-service layout.
- Added a formal mandi price search and record table with commodity, variety/grade, market, district, arrival date, minimum, maximum and modal price.
- Keeps the existing data.gov.in/Agmarknet provider integration, filters, cache and refresh behaviour.
- Displays provider errors and does not generate or estimate missing prices.

## Government Schemes
- Replaced the generic workspace form and JSON analysis output with a searchable scheme directory.
- Includes PM-KISAN, Kisan Credit Card, Soil Health Card, PMKSY and PMFBY information, eligibility overviews, documents/next steps and official portal links.
- Links to myScheme for current Central and State/UT scheme discovery.
- Labels SmartAgro as an independent information service; it does not claim to be a government department or make eligibility decisions.

## Crop Insurance
- Replaced the generic form and saved checklist output with a PMFBY information/service page.
- Covers official enrolment, premium calculator, policy status, broad notified risk categories, farmer process, document preparation and claim support.
- Includes the PMFBY Krishi Rakshak Portal & Helpline number 14447.
- Does not invent premium rates, enrolment deadlines, notified crops, eligibility or claim decisions; farmers are directed to the official portal and current season notification.

## Preservation and validation
- No database schema, authentication, farmer records, crop recommendation logic, GPS/geocoding, weather, or unrelated modules were intentionally changed.
- Python syntax compilation passed.
- Jinja template compilation passed for all detected templates; the three new portal templates also rendered in isolated template checks.
- Full Flask integration tests were not run in this environment because Flask is not installed and dependency installation is unavailable.
- The source V4.41 archive did not include a SQLite database file. Keep the existing production database and persistent storage mount unchanged when deploying this update.


---

# V4.43_MARKET_SCHEMES_INSURANCE_UPGRADE.md

# SmartAgro AI V4.43 – Market, Schemes and Crop Insurance Expansion

## Market Prices
- Expanded mandi search to state, district, market/APMC, commodity, variety, grade, reporting-date range and sort order.
- Added latest reporting date and matching-record summaries, clear filters and refresh action.
- Added minimum, maximum and modal price columns in ₹/quintal, with source reporting date shown per row.
- Added direct Agmarknet and e-NAM references and explicit source/freshness limitations.
- Date filters parse common provider date formats rather than relying only on string sorting.
- Data continues to come from the configured data.gov.in Agmarknet resource. A valid `DATA_GOV_IN_API_KEY`, resource ID and server internet access are required. Filters operate on the provider response currently fetched (up to 1,000 records); no sample or estimated prices are generated.

## Government Schemes
- Expanded the short list into a searchable, filterable directory of 37 farmer-focused schemes and services.
- Coverage includes income support, pension, KCC/credit, crop insurance, irrigation, mechanisation, soil health, organic farming, horticulture, oil palm, solar pumps, infrastructure, market access, procurement, rainfed agriculture, seeds, FPOs, beekeeping, food security, bamboo, livestock, fisheries and food processing.
- Each entry explains benefit/purpose, eligibility overview, documents to prepare, how to apply and the official portal/department link.
- Added official discovery links to myScheme, Karnataka RaithaMitra and FRUITS.
- The catalogue is a curated farmer-focused list, not a claim that every district-level or time-limited notification is listed. Current Government Orders and local targets always take precedence.

## Crop Insurance
- Expanded PMFBY and RWBCIS explanations, risk categories, general farmer premium ceilings, eligibility groups, document checklists, enrolment sequence, loss-intimation actions and grievance support.
- Correctly directs Karnataka farmers to the Karnataka Samrakshane portal. The national PMFBY portal indicates direct NCIP farmer enrolment is not available for Karnataka; the state notification and Samrakshane route must be followed.
- Added official PMFBY FAQ, claim process, helpline 14447, FRUITS and RaithaMitra links.
- Premium figures are presented only as general PMFBY maximum farmer-share ceilings, not as a quote. Actual crops, areas, dates, premium and claims depend on current season notifications and policy terms.

## Preservation and validation
- Modified only the Market Prices, Government Schemes and Crop Insurance page logic plus README/release notes.
- No database schema, login/authentication, farmer records, crop recommendation engine, GPS/weather, or unrelated module code was intentionally changed.
- `python -m py_compile app.py` passed.
- Jinja templates for market prices, scheme directory and crop insurance parsed and rendered with test context.
- Full Flask integration tests and live provider calls were not run in this environment because Flask is not installed and outbound network access is unavailable. Live mandi results require the configured API key and host network access.


---

# V4.44_MANDI_FILTERS_AND_FARMER_CLARITY.md

# SmartAgro AI V4.44 – Mandi filters and farmer-facing clarity

## Market Prices
- India-wide States and Union Territories are selectable.
- State selection loads district options from matching government mandi records.
- District and commodity selections cascade to APMC/market, variety and grade options.
- Selected filters are sent to the data.gov.in resource API, not only applied to the first unfiltered response page.
- Longer provider timeout and filter-specific successful-response caching.
- No estimated prices are generated. If the official feed is unavailable, SmartAgro shows a clear source error instead of invented values.
- The data.gov.in API key and resource access must be configured on the hosting service.

## Crop recommendation images
- Removed automatic AI image generation requests and crop-name image preview calls from farmer-facing pages.
- Recommendation cards show crop names and agronomic facts without AI image generation banners.

## Government schemes
- Removed the generic myScheme discovery-directory call-to-action from the farmer's scheme page.
- Scheme cards point to the scheme's official portal where a direct online route exists. For schemes administered by a bank, CSC or district department, the page states that route instead of presenting an unrelated search page as an application form.

## Crop insurance
- Added a plain-language explanation and a simple three-step farmer path at the top.
- Clarified headings for coverage, farmer premium, eligibility, documents, Karnataka enrolment and reporting crop damage.
- Karnataka's Samrakshane route remains the state-specific enrolment destination.

## Preservation
- No intentional changes to farmer login, registration, SQLite schema, farm records, crop recommendation calculations, GPS/weather modules or unrelated workspaces.
- The production SQLite database is not included in this source ZIP; retain the existing persistent disk and database path during deployment.


---

# V4.45_MARKET_IMAGE_SCHEMES_FERTILIZER_REPAIR.md

# SmartAgro AI V4.45 – Market, Images, Schemes and Fertilizer Repair

## Market Prices
- Initial page load no longer requests an unfiltered national mandi feed. It waits for the farmer to select a state / filters and submit, or press refresh.
- Mandi options endpoint now returns safe JSON on failures; it does not allow provider errors to become an unhandled 500.
- Market route catches provider-fetch exceptions and displays a service notice while preserving filter state.
- Actual prices remain provider-sourced only; no estimated or sample mandi prices are generated. A valid `DATA_GOV_IN_API_KEY`, resource ID, outbound network access and provider availability remain necessary.

## Crop images
- Removed OpenAI image-generation request and `OPENAI_API_KEY` dependency from crop images.
- Added on-demand exact-crop prompt generation using Pollinations classic endpoint (`image.pollinations.ai/prompt`).
- Crop recommendation cards provide a Generate crop photo button; successful images are cached locally.
- The public Pollinations quick-start currently documents anonymous image generation without an account/key, with a limit of about one image per 45 seconds per IP. SmartAgro enforces a 45-second global server cooldown. This third-party provider can still fail or change its service.

## Government Schemes
- Rebuilt scheme cards with clearer visual hierarchy, category/level tags, four structured information panels, and prominent application actions.
- Known direct routes are used for PM-KISAN registration, PM-KMY, Karnataka Samrakshane (PMFBY in Karnataka), Soil Health Card and KCC discovery/application channel.
- Where no universal direct online form is published, the action is explicitly labelled Official service & application guidance. It is better not to misrepresent a department homepage as a direct application form.

## Fertilizer Advisor
- Added SSP, NPK 10:26:26, NPK 12:32:16, NPK 20:20:0, magnesium sulphate, ferrous sulphate, borax/boron and neem cake entries.
- Replaced empty pack placeholders with local illustrative fertilizer category pack images. Each is marked as an illustrative reference, not a brand/product photograph.
- Added a 15-item price-reference table. Urea ₹242/45kg and DAP ₹1,350/50kg reflect current government-supported references; other rows are TNAU local market reference snapshots dated 29 Sep 2026 and are not guaranteed current local dealer prices.
- Sources: PIB current fertilizer price update; TNAU fertilizer price reference.

## Preservation and verification
- No SQLite DB, login/authentication, farmer records, farm records or schema changes. No unrelated feature modules intentionally changed.
- `python -m py_compile app.py` passed. 22 Jinja fragments parsed without errors.
- Flask integration tests and live Render/API calls could not be run in this environment because Flask is not installed and the live deployment is not connected.


---

# V4.46_CLOUDFLARE_IMAGE_GENERATION.md

# SmartAgro AI V4.46 – Cloudflare FLUX Image Generation

## Shared image generation
- Replaced the anonymous Pollinations endpoint with Cloudflare Workers AI REST API using `@cf/black-forest-labs/flux-1-schnell`.
- Uses `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` from server environment variables only; credentials are never sent to the browser.
- Preserves `/api/crop-image/<slug>` and `/api/ai-crop-image/<slug>` routes so existing crop-card UI continues to work.
- Verified local crop images take priority; generated exact-crop images are cached in `static/crop-images/<slug>-ai.jpg` and reused on subsequent requests.
- Uses a server-side generation lock, short failure cooldown, request timeout, response validation and clear missing-credentials/quota errors.
- Removed the anonymous-provider 45-second cooldown. Cloudflare's own rate and daily Neuron limits apply.
- The only active AI text-to-image feature found in V4.45 was the shared crop-photo endpoint used by Crop Recommendation cards. Other site imagery is static editorial imagery, not generated on request.

## Setup on Render
1. Cloudflare Dashboard → Workers & Pages → Workers AI; obtain the Account ID.
2. Create an API token with permission to use Workers AI for the account.
3. Add `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` under Render → Environment.
4. Redeploy. Do not commit the token to GitHub or put it in client-side JavaScript.

## Free allowance and limitations
Cloudflare currently documents 10,000 Neurons per day on the Workers Free plan, resetting at 00:00 UTC. FLUX.1 Schnell is billed by 512×512 tiles and steps; the actual number of images depends on dimensions and steps. Once the free daily allowance is exhausted, requests can fail until reset. See official pricing: https://developers.cloudflare.com/workers-ai/platform/pricing/ and model usage: https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/.

## Validation
- `python -m py_compile app.py` passed.
- Existing route names and UI fetch URLs preserved.
- Live Cloudflare generation cannot be verified without the user's Cloudflare credentials and Render deployment.


---

# V4.47_MARKET_SPEED_THEMES_REPAIR.md

# SmartAgro AI V4.47 — Mandi filters, responsiveness and themes

- Reworked mandi request caching: state-level records can serve narrower district/commodity/APMC/variety/grade searches without a second provider request.
- Increased successful response cache lifetime to 15 minutes; manual refresh bypasses cache.
- Removed the automatic retry after mandi provider timeout and reduced connection/read timeout to 3/8 seconds to avoid long page hangs.
- Added visible filter-loading and provider-error status text; added submit progress feedback.
- Kept official data-only price display; no estimated mandi prices are generated.
- Added Midnight, Ocean, Charcoal, Purple and Forest dark themes alongside Night and Sunrise; theme choice persists in browser local storage.
- Preserved existing Cloudflare FLUX image integration, farmer modules and database code.

## Configuration / limitations

- `DATA_GOV_IN_API_KEY` and the correct `MARKET_RESOURCE_ID` are still required for live mandi records.
- Dependent filter choices are drawn from the official mandi resource response for the selected state and subsequent filters. If the provider does not return records or is unavailable, SmartAgro reports that condition rather than fabricating districts, crops, APMCs, varieties or grades.
- The shorter timeout improves responsiveness but a slow provider may return a temporary unavailable message; retry or use the manual refresh after provider recovery.
- No live Render deployment test was possible in this build environment.


---

# V4.48_RELEASE_NOTES.md

# SmartAgro AI V4.48 — Mandi filters and selectable themes

## Changes made to the uploaded V4.47 source

- Corrected the data.gov.in exact-filter parameter names to lowercase resource fields (`state`, `district`, `commodity`, `market`, `variety`, `grade`). The previous adapter sent title-case names, which could prevent the provider from applying dependent filters correctly.
- Added an offline district fallback for Karnataka, Chhattisgarh, Andhra Pradesh, Goa, Kerala, Tamil Nadu, Telangana, Maharashtra and Madhya Pradesh. The complete state/UT selector remains available.
- Added a common commodity fallback list so the crop selector does not become empty when the live provider is unavailable.
- Kept APMC market, variety, grade and price observations strictly source-backed. They are not invented when the official data provider is unavailable.
- Updated the `/api/mandi-options` response to remain HTTP 200 with clear source status and local filter fallback data, preventing a provider outage from breaking the dependent-filter request.
- Prevented an empty API response from erasing an already populated filter list in the browser.
- Added a submit-button watchdog to re-enable the search button if the browser remains on the page after a slow navigation.
- Replaced the theme-cycle button with an explicit selectable theme dropdown: Default, Night Green, Midnight Blue, Deep Ocean, Charcoal, Royal Purple, Forest Green and Sunrise. Theme choice remains stored in localStorage.
- Updated the application health/version response to report `4.48`.

## Important live-service requirements

- Render must still have `DATA_GOV_IN_API_KEY` set and active for the Agmarknet resource.
- `MARKET_RESOURCE_ID` must point to the intended data.gov.in resource; the default remains the existing Agmarknet resource ID.
- APMC, variety, grade and live prices still depend on official provider records. No prices are generated or estimated.
- Offline district fallback is currently bundled for the nine states listed above. Other states remain selectable, but their district options are populated from the official mandi response when available. Extend `MANDI_DISTRICT_MASTER` to add more offline district coverage.
- No live Render deployment test was possible in this build environment. Python syntax compilation passed; pytest collection could not run because Flask is not installed in the build environment.

## Data preservation

- No database schema, database path, user table, password hashing, session, uploads, reports or farmer-record code was intentionally changed.
- Existing `.env` files and deployment secrets are not included in the ZIP. Keep the existing Render environment variables and persistent disk unchanged.


---

# V4.49_MANDI_AND_CROP_PRICE_FIX.md

# SmartAgro AI V4.49 – Mandi reliability and crop market-price integration

- Increased bounded mandi provider read timeout from 8 to 18 seconds.
- Added stale-if-error reuse for previously verified official mandi observations (up to 48 hours); original reporting dates are preserved and a warning is shown.
- Crop recommendation and crop comparison now request mandi records scoped to the farmer's saved state and district, rather than always querying an unfiltered national first page.
- Shared mandi cache reduces duplicate provider calls between the Market Prices page and crop tools.
- When district-level records are absent, the crop tools can fall back to verified state-level observations, clearly identifying the actual market and district.
- No estimated or synthetic prices are created.
- Crop comparison passes market observations to the shared scoring engine and both crop tools display the matched quote when available.

Deployment note: verify DATA_GOV_IN_API_KEY, MARKET_RESOURCE_ID and outbound access to api.data.gov.in in Render. Live provider availability cannot be guaranteed by application code.


---

# V4.50_CROP_WORKSPACE_REPAIR.md

# SmartAgro AI V4.50 — Crop Workspace Repair

## Fixed
- Fixed `UnboundLocalError: cannot access local variable 'q'` by renaming the Government Schemes local search variable to `scheme_query`, preserving the shared SQL helper `q()` for database operations.
- Reworked Seed Selection, Crop Rotation and Intercropping result screens into focused farmer-facing cards instead of exposing raw internal dictionary keys and unrelated metadata.
- Increased result typography to a readable medium size and improved spacing and hierarchy.
- Expanded crop dropdowns in Seed Selection, Crop Rotation and Intercropping to the complete crop catalogue.
- Added crop-specific image cards for selected crops. The existing Cloudflare Workers AI FLUX Schnell endpoint generates and caches images; selected crop images are requested automatically after analysis, with a retry button if the image provider is unavailable.
- Kept conservative agricultural guidance: no invented variety names, row ratios, yields or guarantees.
- Preserved existing database, farmer accounts, routes, API integrations and all unrelated modules.

## Required image service configuration
For AI crop images, configure `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` in Render. Images are cached in the app's persistent data directory. Without these credentials, the page retains a retry control and reports image generation unavailability; it does not display a fabricated image.

## Validation
- `app.py` and `farmer_decision_engine.py` pass Python AST/syntax validation.
- The embedded workspace Jinja template parses successfully.
- Full Flask runtime and live Cloudflare image generation were not tested in this build environment because Flask is not installed and no Cloudflare credentials are available here.


---

# V4.51_COMPLETE_FARMER_EXPERIENCE_UPGRADE.md

# SmartAgro AI V4.51 – Complete Farmer Experience Upgrade

- Removed the full-screen intro video and sidebar logo image; retained text branding.
- Repaired crop-image button event handling using delegated clicks. The prior script executed before crop cards existed, so it attached no handlers. Image generation remains dependent on configured Cloudflare Workers AI credentials and a supported crop slug.
- Added configurable Groq API base URL, current default chat model and model fallback for model-not-found responses.
- Expanded Fertilizer & Crop Input Advisor with manual, battery and power sprayers plus nozzle accessories. Price bands are explicitly indicative, not live dealer quotes.
- Added irrigation stage/soil inputs and practical field checklist.
- Improved crop rotation/intercropping result explanations and added links back to Crop Recommendation.
- Deferred shared Bootstrap/Chart.js scripts to reduce render blocking.

## Render environment
- `GROQ_API_KEY` valid Groq API key
- `GROQ_API_BASE_URL=https://api.groq.com/openai/v1`
- `GROQ_MODEL=llama-3.3-70b-versatile` (must be enabled for your Groq account)
- `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` for generated crop images

No credentials are embedded in this release. Farmer database and existing application tables are unchanged.


---

# V4.52_AGRO_SPHERE_BRANDING_AND_CROP_IMAGE_FIX.md

# AGRO SPHERE V4.52 – Official Branding & Crop Image Repair

- Added the supplied AGRO SPHERE logo to the authenticated website navigation and app splash experience.
- Replaced the PWA 192px/512px app icons with the supplied logo; the manifest now uses the exact AGRO SPHERE tagline.
- Added two responsive six-second cinematic MP4 app introductions: vertical 9:16 for mobile and landscape 16:9 for desktop. Both use the supplied logo and a forest-green/gold digital-globe-to-farmland-to-brand reveal. The intro appears once per browser session and then reveals the home screen.
- Kept Crop Recommendation's existing crop-image generation endpoint and Cloudflare FLUX.1 Schnell provider unchanged. Seed Selection, Crop Rotation and Intercropping use that same shared endpoint and crop catalogue.
- Improved crop-image button feedback, added polling while another image request is being generated, and fixed image-load handler ordering to avoid missed image-load events.
- Hardened crop slug normalization while continuing to allow only crop names in the official built-in crop catalogue.

## Image-generation configuration

The image-generation provider requires these Render environment variables: `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`, with Workers AI access enabled for `@cf/black-forest-labs/flux-1-schnell`. The same provider powers all four crop-image workflows. No API credentials are embedded in this archive. If those variables are missing or the provider quota is exhausted, the UI now displays a retryable explanation rather than silently doing nothing.

## Validation

- `app.py` passes Python AST parsing and bytecode compilation.
- Full pytest execution could not be completed in this environment because Flask is not installed and package installation is blocked by unavailable network access.


---

# V4.53_RESPONSIVE_PUBLIC_DASHBOARD.md

# V4.53 - Responsive login and public administrative overview

- Added an animated AGRO SPHERE login experience with floating agriculture-themed symbols and reduced-motion support.
- Added `/public-review`, a public read-only dashboard showing aggregate platform metrics and anonymized activity only.
- Preserved `/admin` as the authenticated administrator dashboard; no private farmer details are exposed publicly.
- Added mobile header, selector, profile wrapping and content overflow fixes.
- No database schema or existing crop/market feature logic was changed.

Note: this application currently records platform accounts, farms, recommendations, community posts, uploads and activity. It does not contain a dedicated government-scheme application review table, so the public dashboard does not claim to show individual scheme approval statuses.


---

# V4.54_PUBLIC_PLATFORM_ADMIN_DASHBOARD.md

# AGRO SPHERE V4.54 – Public Platform Administration Dashboard

- Clarified the public administrative dashboard as a platform-level AGRO SPHERE transparency view, not a government-scheme dashboard.
- Added `/public-admin`; retained `/public-review` as a compatibility alias.
- Added aggregate metrics for users, farmers, farms, crop recommendations, soil records, AI assistant message volume, saved results, community posts, farm tasks and uploads.
- Added a seven-day activity chart grouped by date only. No event text, user IDs, IP hints, paths or personal records are exposed.
- Added service-area overview, privacy explanation and administrator sign-in link.
- Added responsive card and chart layouts for narrow mobile screens.
- Existing protected `/admin` route and administrative controls are unchanged.

Validation: Python compilation and ZIP integrity checked. A live Render deployment and database-backed browser test are still required.

## V4.61 — Official-first crop recommendations with Google Gemini Search fallback
- Added exact-context lookup for manually verified ICAR / State Agricultural University recommendations (state, district, taluk, season, soil and category).
- If no matching official record exists, Gemini performs an official-domain Google Search pass first; only when no matching official recommendation is found does it broaden to credible Indian agricultural research/extension sources.
- Gemini candidate crop names must match the app catalogue and selected category exactly; every candidate is re-ranked by the local strict farm-fit engine.
- Show Google grounding sources and search queries; do not treat AI output as official university advice.
- Graceful fallback when API key is absent, Google is unavailable, sources are missing, or response validation fails.


## V4.67 — Automatic climate and India location selectors
See `V4.67_AUTOMATIC_CLIMATE_LOCATION_AND_EXPLANATIONS.md`.

## V4.68 – 2026-12-27
- Resolved exact Mandya taluk agro-climatic zones from UAS Mandya/UAS Bengaluru evidence; Maddur maps to Zone 6 Southern Dry Zone.
- Removed misleading broad state-region presentation when a verified taluk-level zone is available.
- Added Gemini transient retries and HTTP/API error diagnostics with actionable configuration hints.
- Preserved local crop-fit fallback and official-source evidence separation.
