# Global crop catalogue expansion

## What's included
- A discovery catalogue of 500+ named crops across cereals and pseudo-cereals, pulses, oilseeds, roots and tubers, vegetables and melons, fruits and nuts, spices and herbs, commercial/fibre/sugar/industrial crops, fodder and forage, ornamentals, and medicinal/multipurpose crops.
- Category grouping is intended to cover tropical, subtropical, arid, Mediterranean, temperate and cold-region agriculture.
- Crop names are searchable/browseable through the crop recommendation form's expandable global catalogue.
- Existing profile-based scoring remains the only source of ranked suitability recommendations.

## Important safety and evidence boundary
A catalogue entry is not a suitability recommendation. Only crops with a detailed agronomic profile in `CROP_PROFILES` are currently scored by the transparent recommendation engine. Unprofiled catalogue entries are shown for discovery and must not be assigned generic rainfall, temperature, pH, nutrient, water-demand or season values. This avoids fabricated crop scores.

The current profile-backed engine has 46 crop profiles. Global expansion of scored recommendations requires crop-specific ecological ranges, crop calendars, cultivar and production-system context, and regional validation. FAO ECOCROP/GAEZ is an appropriate starting point for environmental descriptors; FAO Indicative Crop Classification provides a broad crop taxonomy. ECOCROP itself cautions that some species records are sketchy or based on limited literature.

## References
- FAO ECOCROP overview: https://www.fao.org/geospatial/data-and-tools/data-portals/ecocrop/en
- FAO ECOCROP search: https://ecocrop.apps.fao.org/ecocrop/srv/en/home
- FAO GAEZ ECOCROP: https://gaez.fao.org/pages/ecocrop
- FAO Indicative Crop Classification: https://www.fao.org/statistics/methods-and-standards/agriculture/en

## Preserved behavior
Existing guest browsing/session behavior, login, climate retrieval, location cascade, mandi integration, Gemini integration, dashboards and existing crop profiles are not intentionally changed by this patch.
