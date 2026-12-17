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
- [ ] Irrigation and profit calculations checked independently.
- [ ] PDF report opens and contains expected farm data.
- [ ] Kannada text checked visually on desktop and mobile.
- [ ] Groq assistant tested with valid, missing and invalid credentials.
- [ ] OpenWeather tested with valid credentials and unavailable location.
- [ ] Crop Doctor and Weed Detection remain marked as no-model until validated models are installed.
- [ ] Live mandi prices, official schemes, yield prediction and digital-twin features remain disabled until real providers/data are integrated.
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
