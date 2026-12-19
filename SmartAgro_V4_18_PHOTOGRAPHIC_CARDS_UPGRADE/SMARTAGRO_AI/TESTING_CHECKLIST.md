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
