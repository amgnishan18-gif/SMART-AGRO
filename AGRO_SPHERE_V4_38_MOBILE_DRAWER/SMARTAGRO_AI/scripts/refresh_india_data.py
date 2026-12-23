#!/usr/bin/env python3
"""
SmartAgro India 2026 data refresh utility.

This utility keeps data domains separate:
- Karnataka district APY is historical district-level outcome data (not farm soil labels).
- Soil Health Card observations are soil-test records (not crop-success labels).
- Open-Meteo archive/forecast is gridded weather context (not observed farm yield).
- Agmarknet/data.gov.in prices are market observations (not agronomic suitability labels).

Run:
  python scripts/refresh_india_data.py --help
  python scripts/refresh_india_data.py --apy-csv data/raw/karnataka_apy.csv
  python scripts/refresh_india_data.py --soil-csv data/raw/soil_health_card.csv
  python scripts/refresh_india_data.py --weather-lat 12.97 --weather-lon 77.59
  python scripts/refresh_india_data.py --mandi

No data is fabricated. Each imported file receives a SHA-256 and provenance entry.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, os, sys
from datetime import datetime, timezone, date, timedelta
from pathlib import Path
from urllib.parse import urlparse
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = Path(os.getenv("DATA_DIR", str(ROOT / "data"))).expanduser().resolve()
RAW = DATA_ROOT / "raw"
PROCESSED = DATA_ROOT / "processed"
REPORTS = ROOT / "reports"
RAW.mkdir(parents=True, exist_ok=True)
PROCESSED.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

SOURCES = {
    "karnataka_apy": {
        "publisher": "Ministry of Agriculture and Farmers Welfare / Directorate of Economics and Statistics",
        "catalogue": "https://dataful.in/datasets/4561/",
        "coverage": "Karnataka district x crop x season; fiscal years 1997-98 to 2024-25",
        "updated": "15 September 2026 (catalogue update; observations end 2024-25)",
        "use": "District-level historical yield context and a separate yield-regression experiment; not farm-level crop recommendation labels."
    },
    "mandi": {
        "publisher": "Directorate of Marketing and Inspection, Ministry of Agriculture and Farmers Welfare (Agmarknet via data.gov.in)",
        "catalogue": "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi",
        "updated": "Daily when market reports are published; latest observation date must be checked per row.",
        "use": "Current wholesale price context only; not crop suitability ground truth."
    },
    "soil_health_card": {
        "publisher": "Soil Health Card programme / Ministry of Agriculture and Farmers Welfare",
        "catalogue": "https://soilhealth.dac.gov.in/",
        "coverage": "Depends on supplied export; retain sample date, district, depth, method and units.",
        "use": "Soil nutrient evidence; never join to district APY as if it were the same farm."
    },
    "weather_archive": {
        "publisher": "Open-Meteo Historical Weather API (ERA5 / ERA5-Land depending on variable and period)",
        "catalogue": "https://open-meteo.com/en/docs/historical-weather-api",
        "coverage": "Coordinates and requested dates; modelled/reanalysis weather, not a farm rain-gauge observation.",
        "use": "Historical weather context. Do not use as direct crop labels."
    }
}

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def record_file(kind: str, path: Path, rows=None, notes=""):
    item = {
        "kind": kind, "file": str(path.relative_to(ROOT)),
        "sha256": sha256(path), "bytes": path.stat().st_size,
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": SOURCES.get(kind, {}),
        "rows": rows, "notes": notes
    }
    manifest_path = REPORTS / "india_2026_data_manifest.json"
    manifest = {"schema_version": 1, "updated_at_utc": datetime.now(timezone.utc).isoformat(), "files": []}
    if manifest_path.exists():
        try: manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception: pass
    manifest.setdefault("files", [])
    manifest["files"] = [x for x in manifest["files"] if x.get("file") != item["file"]]
    manifest["files"].append(item)
    manifest["updated_at_utc"] = item["recorded_at_utc"]
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(item, indent=2, ensure_ascii=False))

def import_csv(kind, supplied):
    path = Path(supplied).expanduser().resolve()
    if not path.is_file():
        raise SystemExit(f"File not found: {path}")
    # Basic CSV readability/row count; do not silently rewrite or relabel source data.
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise SystemExit(f"{path.name} has no CSV header.")
        rows = sum(1 for _ in reader)
    target = RAW / path.name
    if path != target.resolve():
        target.write_bytes(path.read_bytes())
    record_file(kind, target, rows=rows, notes="Imported as supplied; source columns and units are preserved.")
    return target

def fetch_weather(lat, lon, start, end):
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
        "daily": "temperature_2m_mean,temperature_2m_max,temperature_2m_min,precipitation_sum,rain_sum",
        "timezone": "Asia/Kolkata"
    }
    r = requests.get(url, params=params, timeout=45)
    r.raise_for_status()
    payload = r.json()
    daily = payload.get("daily") or {}
    if not daily.get("time"):
        raise RuntimeError("Weather provider returned no daily observations for this date range.")
    keys = list(daily)
    out = RAW / f"weather_archive_{lat}_{lon}_{start}_{end}.csv".replace(".", "_")
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(keys)
        for i in range(len(daily["time"])):
            writer.writerow([daily[k][i] for k in keys])
    record_file("weather_archive", out, rows=len(daily["time"]),
                notes=f"Coordinates {lat},{lon}; API metadata: {json.dumps(payload.get('daily_units', {}))}")
    return out

def fetch_mandi(api_key, resource_id):
    # The official data.gov.in catalogue currently indicates the resource API may
    # require API activation/request. Fail clearly instead of inventing prices.
    if not api_key:
        raise SystemExit("Set DATA_GOV_IN_API_KEY before using --mandi.")
    url = f"https://api.data.gov.in/resource/{resource_id}"
    params = {"api-key": api_key, "format": "json", "limit": 1000, "offset": 0}
    r = requests.get(url, params=params, timeout=45)
    r.raise_for_status()
    payload = r.json()
    records = payload.get("records") or []
    if not records:
        raise RuntimeError("No mandi records returned. Check resource API activation/key on data.gov.in.")
    out = RAW / f"agmarknet_mandi_{date.today().isoformat()}.csv"
    fields = sorted({k for row in records for k in row.keys()})
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    record_file("mandi", out, rows=len(records),
                notes="Only provider-returned observations saved. Check arrival_date; this first-page extract is not a complete national history.")
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apy-csv", help="Existing Karnataka district APY CSV downloaded from the linked catalogue.")
    ap.add_argument("--soil-csv", help="Existing Soil Health Card export CSV; retain sample dates and units.")
    ap.add_argument("--weather-lat", type=float)
    ap.add_argument("--weather-lon", type=float)
    ap.add_argument("--weather-start", default=(date.today()-timedelta(days=365*5)).isoformat())
    ap.add_argument("--weather-end", default=(date.today()-timedelta(days=1)).isoformat())
    ap.add_argument("--mandi", action="store_true", help="Fetch current mandi observations from data.gov.in.")
    ap.add_argument("--market-resource-id", default=os.getenv("MARKET_RESOURCE_ID", "9ef84268-d588-465a-a308-a864a43d0070"))
    args = ap.parse_args()
    done = False
    if args.apy_csv: import_csv("karnataka_apy", args.apy_csv); done = True
    if args.soil_csv: import_csv("soil_health_card", args.soil_csv); done = True
    if (args.weather_lat is None) != (args.weather_lon is None):
        ap.error("Provide both --weather-lat and --weather-lon.")
    if args.weather_lat is not None:
        fetch_weather(args.weather_lat, args.weather_lon, args.weather_start, args.weather_end); done = True
    if args.mandi:
        fetch_mandi(os.getenv("DATA_GOV_IN_API_KEY", ""), args.market_resource_id); done = True
    if not done:
        ap.print_help()
        print("\nNo data was downloaded. Import a verified CSV or request a weather/mandi refresh.")
if __name__ == "__main__":
    main()
