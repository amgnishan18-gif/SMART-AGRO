"""Evidence-aware farmer context and soil-test summaries for SmartAgro.

This module deliberately reports supplied records and missing evidence; it does
not infer soil nutrient sufficiency, prescribe fertilizer doses, or fabricate
weather, market, yield, or groundwater observations.
"""
from collections import defaultdict


def _get(row, key, default=None):
    try:
        value = row[key]
    except (KeyError, TypeError, IndexError):
        value = default
    return default if value in (None, "") else value


def soil_test_summary(record):
    if not record:
        return {"available": False, "message": "No soil test has been saved for this farmer yet."}
    values = {}
    for key in ("ph", "n", "p", "k"):
        raw = _get(record, key)
        try:
            values[key] = float(raw) if raw is not None else None
        except (TypeError, ValueError):
            values[key] = None
    ph = values["ph"]
    if ph is None:
        ph_note = "pH was not recorded."
    elif ph < 5.5:
        ph_note = "The recorded pH is acidic; confirm with the soil laboratory and local extension guidance."
    elif ph <= 7.5:
        ph_note = "The recorded pH is in a broad near-neutral screening band; crop-specific suitability still varies."
    else:
        ph_note = "The recorded pH is alkaline; confirm with the soil laboratory and local extension guidance."
    present = [key.upper() for key in ("n", "p", "k") if values[key] is not None]
    return {
        "available": True,
        "recorded_at": _get(record, "created_at"),
        "values": values,
        "nutrients_recorded": present,
        "ph_interpretation": ph_note,
        "nutrient_interpretation": (
            "N-P-K values are displayed as entered. Their units and laboratory method must be confirmed before interpreting sufficiency or calculating inputs."
            if present else "No N-P-K values were recorded; do not infer nutrient status."
        ),
        "boundary": "Screening summary only. It is not a fertilizer recommendation or a substitute for a locally interpreted soil test.",
    }


def build_farmer_context(user, farms, latest_soil=None, pending_tasks=0, recent_journal=None):
    farms = list(farms or [])
    areas = defaultdict(float)
    for farm in farms:
        try:
            areas[str(_get(farm, "unit", "unspecified"))] += float(_get(farm, "area", 0) or 0)
        except (TypeError, ValueError):
            continue
    farm_rows = []
    for farm in farms[:12]:
        farm_rows.append({
            "name": _get(farm, "name"), "village": _get(farm, "village"), "taluk": _get(farm, "taluk"),
            "district": _get(farm, "district"), "state": _get(farm, "state"),
            "area": _get(farm, "area"), "area_unit": _get(farm, "unit"),
            "soil_type": _get(farm, "soil"), "water_availability": _get(farm, "water"),
            "irrigation_method": _get(farm, "irrigation"),
            "previous_crops": _get(farm, "previous_crops"),
            "current_crops": _get(farm, "current_crops"),
        })
    return {
        "farmer": {"name": _get(user, "name"), "state": _get(user, "state"),
                   "district": _get(user, "district"), "preferred_language": _get(user, "language", "en")},
        "farm_count": len(farms),
        "area_by_unit": {unit: round(value, 3) for unit, value in areas.items()},
        "farms": farm_rows,
        "latest_soil_test": soil_test_summary(latest_soil),
        "pending_farm_tasks": int(pending_tasks or 0),
        "recent_field_notes": [
            {"crop": _get(row, "crop"), "activity": _get(row, "activity"),
             "date": _get(row, "activity_date"), "notes": _get(row, "notes")}
            for row in (recent_journal or [])[:5]
        ],
        "missing_context": [label for label, present in (
            ("farm records", bool(farms)), ("soil test", bool(latest_soil)),
            ("village and taluk", any(_get(f, "village") and _get(f, "taluk") for f in farms)),
            ("district", bool(_get(user, "district"))),
            ("crop and crop stage", any(_get(f, "current_crops") for f in farms)),
        ) if not present],
        "safety_note": "Use only the supplied records. Ask for missing crop, stage, soil, location or measurement details when essential; never invent local observations or input doses.",
    }
