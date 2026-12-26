"""Transparent seasonal crop-water and irrigation estimate helpers.

Seasonal ETc reference ranges are indicative FAO planning values, not a
field-specific irrigation schedule. Effective rainfall and application
-efficiency are simplified screening assumptions and must be locally checked.
"""
from __future__ import annotations

# FAO approximate seasonal crop water needs (mm/total growing period).
# Where a crop is not explicitly listed, it is deliberately not guessed.
CROP_WATER_MM = {
    "rice": (450, 700), "paddy": (450, 700),
    "wheat": (450, 650), "barley": (450, 650),
    "maize": (500, 800), "corn": (500, 800),
    "ragi": (450, 650), "sorghum": (450, 650), "jowar": (450, 650),
    "pearl millet": (450, 650), "millet": (450, 650),
    "groundnut": (500, 700), "peanut": (500, 700),
    "soybean": (450, 700), "sunflower": (600, 1000), "cotton": (700, 1300),
    "sugarcane": (1500, 2500), "banana": (1200, 2200),
    "potato": (500, 700), "tomato": (400, 800), "onion": (350, 550),
    "cabbage": (350, 500), "melon": (400, 600), "watermelon": (400, 600),
    "pea": (350, 500), "peas": (350, 500), "pepper": (600, 900),
    "bean": (300, 500), "beans": (300, 500),
}

EFFICIENCY = {"drip": 0.90, "sprinkler": 0.75, "surface": 0.60, "flood": 0.60, "furrow": 0.60}
CROP_ALIASES = {"paddy rice": "rice", "corn": "maize", "finger millet": "ragi",
                "peanut": "groundnut", "sugar cane": "sugarcane"}
METHOD_ALIASES = {"surface irrigation": "surface", "flood irrigation": "flood",
                  "furrow irrigation": "furrow", "drip irrigation": "drip",
                  "sprinkler irrigation": "sprinkler"}
AREA_TO_HA = {"hectare": 1.0, "ha": 1.0, "acre": 0.404685642, "acres": 0.404685642,
              "guntha": 0.010117141, "square meter": 0.0001, "m2": 0.0001}


def estimate_irrigation(crop: str, area: float, unit: str = "acre", rainfall_mm: float = 0,
                        method: str = "drip", effective_rainfall_fraction: float = 0.8):
    key = " ".join(str(crop or "").lower().replace("-", " ").split())
    key = CROP_ALIASES.get(key, key)
    if key not in CROP_WATER_MM:
        return {"available": False, "message": "No supported reference water range is available for this crop. Do not substitute a guessed value."}
    try:
        area = float(area); rainfall_mm = float(rainfall_mm)
    except (TypeError, ValueError):
        return {"available": False, "message": "Enter valid land area and seasonal rainfall values."}
    unit_key = str(unit or "acre").lower().strip()
    try:
        effective_rainfall_fraction = float(effective_rainfall_fraction)
    except (TypeError, ValueError):
        return {"available": False, "message": "Effective rainfall fraction must be a number between 0 and 1."}
    if (area <= 0 or area > 1e7 or unit_key not in AREA_TO_HA
            or rainfall_mm < 0 or rainfall_mm > 10000
            or not 0 <= effective_rainfall_fraction <= 1):
        return {"available": False, "message": "Check area, area unit, seasonal rainfall and effective-rainfall fraction (0–1)."}
    method_key = " ".join(str(method or "drip").lower().replace("-", " ").split())
    method_key = METHOD_ALIASES.get(method_key, method_key)
    if method_key not in EFFICIENCY:
        return {"available": False, "message": "Choose a supported irrigation method: drip, sprinkler, surface, flood or furrow."}
    efficiency = EFFICIENCY[method_key]
    low, high = CROP_WATER_MM[key]
    mid = (low + high) / 2
    effective_rain = rainfall_mm * effective_rainfall_fraction
    net_low = max(0.0, low - effective_rain)
    net_mid = max(0.0, mid - effective_rain)
    net_high = max(0.0, high - effective_rain)
    gross_mid = net_mid / efficiency
    hectares = area * AREA_TO_HA[unit_key]
    # 1 mm over 1 hectare = 10 cubic metres.
    return {
        "available": True, "crop": crop, "reference_low_mm": low, "reference_high_mm": high,
        "reference_mid_mm": round(mid, 1), "effective_rainfall_mm": round(effective_rain, 1),
        "net_irrigation_low_mm": round(net_low, 1), "net_irrigation_mid_mm": round(net_mid, 1),
        "net_irrigation_high_mm": round(net_high, 1), "gross_irrigation_mid_mm": round(gross_mid, 1),
        "efficiency_pct": round(efficiency * 100), "area_ha": round(hectares, 4),
        "net_volume_m3": round(net_mid * hectares * 10, 1),
        "gross_volume_m3": round(gross_mid * hectares * 10, 1),
        "source_note": f"Indicative seasonal crop-water range; effective rainfall is assumed at {effective_rainfall_fraction:.0%} of entered seasonal rainfall. Validate with local soil, crop stage, ETo/Kc and irrigation scheduling. For paddy, this ET-based estimate excludes land preparation, ponding and seepage/percolation losses.",
    }
