"""District APY context for farmer-facing crop recommendations.

All outputs are district aggregates. They are never used as farm-level labels,
individual yield forecasts, or inputs to the farm suitability score.
"""
from __future__ import annotations
import csv, re, unicodedata
from pathlib import Path
from statistics import median


def _norm(value):
    value = unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', value).strip()


def _year(value):
    match = re.search(r'(19|20)\d{2}', str(value or ''))
    return int(match.group()) if match else None


def _pick(headers, *names):
    lookup = {_norm(h): h for h in headers}
    for name in names:
        key = _norm(name)
        if key in lookup:
            return lookup[key]
        for normalized, original in lookup.items():
            if normalized.startswith(key + ' '):
                return original
    return None


def load_apy(path: Path):
    if not path.is_file():
        return [], None
    try:
        with path.open('r', encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            cols = {
                'crop': _pick(headers, 'crop', 'crop_name', 'commodity'),
                'district_lgd': _pick(headers, 'district_as_per_lgd'),
                'district_source': _pick(headers, 'district_as_per_source', 'district', 'district_name'),
                'season': _pick(headers, 'season', 'crop_season'),
                'year': _pick(headers, 'fiscal_year', 'year', 'financial_year'),
                'yield': _pick(headers, 'crop_yield', 'yield', 'yield_kg_ha'),
                'area': _pick(headers, 'area', 'area_ha', 'area (ha)'),
                'production': _pick(headers, 'production', 'production_tonnes', 'production (tonnes)'),
                'unit': _pick(headers, 'unit', 'yield_unit'),
            }
            required = ('crop', 'season', 'year', 'yield')
            if any(not cols[k] for k in required) or not (cols['district_lgd'] or cols['district_source']):
                return [], 'APY CSV is present, but its columns do not match the supported crop, district, season, year and yield fields.'
            rows = []
            for row in reader:
                crop = (row.get(cols['crop']) or '').strip()
                district = ((row.get(cols['district_lgd']) if cols['district_lgd'] else '') or (row.get(cols['district_source']) if cols['district_source'] else '') or '').strip()
                season = (row.get(cols['season']) or '').strip()
                yr = _year(row.get(cols['year']))
                try: yld = float(str(row.get(cols['yield'], '')).replace(',', '').strip())
                except (TypeError, ValueError): continue
                if not crop or not district or not season or not yr or yld <= 0:
                    continue
                try: area = float(str(row.get(cols['area'], '')).replace(',', '')) if cols['area'] else None
                except (TypeError, ValueError): area = None
                yield_header = str(cols['yield']).lower()
                source_unit = (row.get(cols['unit']) or '') if cols['unit'] else ''
                unit_text = (source_unit + ' ' + yield_header).lower()
                unit = 'kg/ha' if 'kg per hectare' in unit_text or 'kg/hectare' in unit_text or 'kg/ha' in unit_text or 'kg_per_ha' in unit_text else ('tonnes/ha' if 'tonne' in unit_text else 'source-reported units')
                rows.append({'crop': crop, 'district': district, 'season': season, 'year': yr, 'yield': yld, 'area': area, 'unit': unit})
            return rows, None
    except (OSError, UnicodeError, csv.Error) as exc:
        return [], f'Could not read the imported APY CSV: {exc}'


def district_crop_context(path: Path, district: str, season: str = '', crop_names=None):
    """Return recent district crop history and crop-specific yield benchmarks."""
    rows, error = load_apy(path)
    if error:
        return {'available': False, 'message': error, 'district': district or ''}
    if not rows:
        return {'available': False, 'message': 'No validated Karnataka district APY file is installed yet. Import the official district crop Area, Production and Yield CSV to enable this section.', 'district': district or ''}
    wanted = _norm(district)
    districts = sorted({r['district'] for r in rows}, key=lambda x: len(_norm(x)), reverse=True)
    matched = next((d for d in districts if _norm(d) == wanted), None)
    if not matched and wanted:
        partials = [d for d in districts if _norm(d) in wanted or wanted in _norm(d)]
        if len(partials) == 1:
            matched = partials[0]
        elif len(partials) > 1:
            return {'available': False, 'message': 'The district name is ambiguous in the APY dataset. Enter the full official district name.', 'district': district or ''}
    if not matched:
        return {'available': False, 'message': 'The entered location did not match a district name in the imported APY file. Enter the district name directly.', 'district': district or ''}
    district_rows = [r for r in rows if _norm(r['district']) == _norm(matched)]
    if season:
        district_rows = [r for r in district_rows if _norm(season) in _norm(r['season'])]
    if not district_rows:
        return {'available': False, 'message': f'No APY observations were found for {matched} in the selected season.', 'district': matched}
    latest = max(r['year'] for r in district_rows)
    recent_floor = latest - 4
    recent = [r for r in district_rows if r['year'] >= recent_floor]
    # Crop history uses the latest observed year and is kept separate from farm suitability.
    latest_rows = [r for r in district_rows if r['year'] == latest]
    totals = {}
    for r in latest_rows:
        key = r['crop']
        totals[key] = totals.get(key, 0) + 1
    history = sorted(totals, key=lambda c: (-totals[c], c))[:8]
    benchmarks = {}
    for crop in (crop_names or []):
        # Without a selected season, seasonal yields are not pooled into a misleading average.
        if not season:
            continue
        subset = [r for r in recent if _norm(r['crop']) == _norm(crop)]
        if not subset:
            # A crop name may differ slightly in APY source nomenclature; avoid fuzzy cross-crop guesses.
            continue
        values = sorted(r['yield'] for r in subset)
        q1 = values[max(0, round((len(values)-1)*0.25))]
        q3 = values[max(0, round((len(values)-1)*0.75))]
        benchmarks[crop] = {
            'median': round(median(values), 1), 'low': round(q1, 1), 'high': round(q3, 1),
            'unit': subset[0]['unit'],
            'years': f"{min(r['year'] for r in subset)}–{max(r['year'] for r in subset)}",
            'records': len(subset),
        }
    return {
        'available': True, 'district': matched, 'latest_year': latest,
        'history_year': latest, 'history_crops': history,
        'benchmarks': benchmarks, 'period': f'{min(r["year"] for r in recent)}–{latest}',
        'source': 'Karnataka district crop Area, Production and Yield (APY) records',
        'message': ''
    }


def crop_district_locations(path: Path, crop: str, season: str = "", limit: int = 12):
    """Find districts with recent APY records for a crop; historical presence only."""
    rows, error = load_apy(path)
    if error or not rows:
        return {"available": False, "message": error or "Import the official Karnataka district APY CSV to enable evidence-based crop-location results.", "locations": []}
    wanted = _norm(crop)
    matched = [r for r in rows if _norm(r["crop"]) == wanted and _norm(r["district"]) not in {"state total", "karnataka", "total"} and (not season or _norm(season) in _norm(r["season"]))]
    if not matched:
        return {"available": False, "message": "No exact crop and season match was found in the imported APY records. Check the source crop name or season.", "locations": []}
    latest = max(r["year"] for r in matched)
    floor = latest - 4
    recent = [r for r in matched if r["year"] >= floor]
    grouped = {}
    for row in recent:
        item = grouped.setdefault(row["district"], {"district": row["district"], "yields": [], "years": [], "records": 0})
        item["yields"].append(row["yield"]); item["years"].append(row["year"]); item["records"] += 1
    locations = []
    for item in grouped.values():
        vals = sorted(item["yields"])
        locations.append({"district": item["district"], "median_yield": round(median(vals), 1),
            "unit": next((r["unit"] for r in recent if r["district"] == item["district"]), "source-reported units"),
            "period": f"{min(item['years'])}–{max(item['years'])}", "records": item["records"]})
    locations.sort(key=lambda x: (-x["median_yield"], -x["records"], x["district"]))
    return {"available": True, "crop": crop, "season": season, "latest_year": latest,
            "period": f"{min(r['year'] for r in recent)}–{latest}", "locations": locations[:max(1, min(int(limit), 50))],
            "message": "These districts have historical APY observations for the selected crop. This is evidence of past cultivation/yield, not a guarantee of present-day suitability."}
