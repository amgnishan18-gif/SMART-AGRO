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
