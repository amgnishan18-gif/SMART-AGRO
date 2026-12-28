"""Evidence-aware agro-climatic context for Indian crop screening.

National classification is intentionally broad. Karnataka district mappings
are shown as candidate NARP zones; districts spanning several zones require
 taluk-level verification. This module does not invent village soil or weather.
"""
from __future__ import annotations

# Broad Planning Commission agro-climatic regions. A state may span more than
# one region; this state-level label is context only, never a crop hard-filter.
_STATE_REGIONS = {
    "jammu and kashmir": ["Western Himalayan"], "ladakh": ["Western Himalayan"],
    "himachal pradesh": ["Western Himalayan"], "uttarakhand": ["Western Himalayan"],
    "arunachal pradesh": ["Eastern Himalayan"], "sikkim": ["Eastern Himalayan"],
    "assam": ["Eastern Himalayan", "Brahmaputra Valley"], "nagaland": ["Eastern Himalayan"],
    "manipur": ["Eastern Himalayan"], "mizoram": ["Eastern Himalayan"],
    "tripura": ["Eastern Himalayan"], "meghalaya": ["Eastern Himalayan"],
    "west bengal": ["Lower Gangetic Plains", "Eastern Himalayan foothills"],
    "bihar": ["Middle Gangetic Plains"], "uttar pradesh": ["Upper/Middle Gangetic Plains"],
    "punjab": ["Trans-Gangetic Plains"], "haryana": ["Trans-Gangetic Plains"],
    "delhi": ["Trans-Gangetic Plains"], "rajasthan": ["Western Dry", "Central Plateau and Hills"],
    "jharkhand": ["Eastern Plateau and Hills"], "chhattisgarh": ["Eastern Plateau and Hills"],
    "madhya pradesh": ["Central Plateau and Hills", "Western Plateau and Hills"],
    "maharashtra": ["Western Plateau and Hills", "Gujarat Plains and Hills (border areas)"],
    "gujarat": ["Gujarat Plains and Hills"], "goa": ["West Coast Plains and Ghats"],
    "karnataka": ["Southern Plateau and Hills", "West Coast Plains and Ghats"],
    "telangana": ["Southern Plateau and Hills"], "andhra pradesh": ["Southern Plateau and Hills", "East Coast Plains and Hills"],
    "tamil nadu": ["Southern Plateau and Hills", "East Coast Plains and Hills"],
    "kerala": ["West Coast Plains and Ghats"], "odisha": ["East Coast Plains and Hills", "Eastern Plateau and Hills"],
    "andaman and nicobar islands": ["Island Region"], "lakshadweep": ["Island Region"],
}

# Official Karnataka NARP ACZ district coverage; districts can occur in more
# than one zone. This is a district-level candidate list, not taluk resolution.
_KA_DISTRICT_ZONES = {
    "kalaburagi": ["North Eastern Transition Zone", "North Eastern Dry Zone"],
    "gulbarga": ["North Eastern Transition Zone", "North Eastern Dry Zone"],
    "bidar": ["North Eastern Transition Zone"],
    "raichur": ["North Eastern Dry Zone", "Northern Dry Zone"],
    "yadgir": ["North Eastern Dry Zone"],
    "ballari": ["Northern Dry Zone"], "bellary": ["Northern Dry Zone"],
    "koppal": ["Northern Dry Zone"], "vijayapura": ["Northern Dry Zone"],
    "bijapur": ["Northern Dry Zone"], "bagalkote": ["Northern Dry Zone"],
    "gadag": ["Northern Dry Zone", "Northern Transition Zone"],
    "dharwad": ["Northern Dry Zone", "Northern Transition Zone", "Hilly Zone"],
    "belagavi": ["Northern Dry Zone", "Northern Transition Zone", "Hilly Zone"],
    "belgaum": ["Northern Dry Zone", "Northern Transition Zone", "Hilly Zone"],
    "tumakuru": ["Central Dry Zone", "Eastern Dry Zone", "Southern Dry Zone"],
    "mandya": ["Southern Dry Zone"], "mysuru": ["Southern Dry Zone", "Southern Transition Zone"],
    "tumkur": ["Central Dry Zone", "Eastern Dry Zone", "Southern Dry Zone"],
    "chitradurga": ["Central Dry Zone"], "davangere": ["Northern Dry Zone", "Central Dry Zone", "Southern Transition Zone"],
    "hassan": ["Central Dry Zone", "Southern Dry Zone", "Southern Transition Zone", "Hilly Zone"],
    "chikkamagaluru": ["Central Dry Zone", "Southern Transition Zone", "Hilly Zone"],
    "chikmagalur": ["Central Dry Zone", "Southern Transition Zone", "Hilly Zone"],
    "bengaluru urban": ["Eastern Dry Zone"], "bengaluru rural": ["Eastern Dry Zone"],
    "bangalore urban": ["Eastern Dry Zone"], "bangalore rural": ["Eastern Dry Zone"],
    "ramanagara": ["Eastern Dry Zone"], "kolar": ["Eastern Dry Zone"],
    "chikkaballapura": ["Eastern Dry Zone"], "chikballapur": ["Eastern Dry Zone"],
    "chamarajanagara": ["Southern Dry Zone"], "chamarajanagar": ["Southern Dry Zone"],
    "mysore": ["Southern Dry Zone", "Southern Transition Zone"],
    "shivamogga": ["Southern Transition Zone", "Hilly Zone"], "shimoga": ["Southern Transition Zone", "Hilly Zone"],
    "kodagu": ["Hilly Zone"], "coorg": ["Hilly Zone"],
    "uttara kannada": ["Hilly Zone", "Coastal Zone"], "north kanara": ["Hilly Zone", "Coastal Zone"],
    "dakshina kannada": ["Coastal Zone"], "south kanara": ["Coastal Zone"], "udupi": ["Coastal Zone"],
}


def resolve_agroclimatic_context(state: str = "", district: str = "", taluk: str = "") -> dict:
    state_key = " ".join((state or "").casefold().replace("&", "and").split())
    district_key = " ".join((district or "").casefold().replace("district", "").strip().split())
    taluk_key = " ".join((taluk or "").casefold().replace("taluk", "").replace("tehsil", "").strip().split())
    macro = _STATE_REGIONS.get(state_key, [])
    result = {
        "country": "India", "macro_regions": macro,
        "macro_scope": "Broad state-level planning context only; states can span multiple agro-climatic regions.",
        "narp_zones": [], "zone_scope": "No verified district-zone match. Enter state and district; verify with the local KVK.",
        "taluk": (taluk or "").strip(), "resolution_level": "state",
        "zone_source_name": "Karnataka NARP district coverage",
        "zone_source_url": "https://sujala3lri.karnataka.gov.in/MenuItem.aspx?type=acz",
        "source_basis": "Planning Commission agro-climatic regions and ICAR-NARP classification.",
    }
    # UAS Mandya and UAS Bengaluru explicitly list every Mandya taluk,
    # including Maddur, in Zone 6 (Southern Dry Zone). This is a taluk-level
    # match, not a district-level candidate.
    mandya_zone6_taluks = {
        "maddur", "mandya", "malavalli", "nagamangala",
        "krishnarajapet", "k r pet", "kr pet", "pandavapura",
        "srirangapatna", "srirangapatnam",
    }
    if state_key == "karnataka" and district_key in {"mandya", "mandya district"} and taluk_key in mandya_zone6_taluks:
        result["macro_regions"] = ["Southern Plateau and Hills Region (X)"]
        result["narp_zones"] = ["Zone 6 – Southern Dry Zone"]
        result["resolution_level"] = "taluk"
        result["zone_source_name"] = "UAS Mandya / UAS Bengaluru taluk coverage"
        result["zone_source_url"] = "https://uasmandya.edu.in/research-zonal/"
        result["zone_scope"] = (f"Taluk-level match: {taluk.strip().title()} is explicitly listed in Karnataka Agro-climatic Zone 6 (Southern Dry Zone) by UAS Mandya. This identifies the agro-climatic zone; it does not replace field soil testing or drainage assessment.")
    elif state_key == "karnataka" and district_key:
        zones = _KA_DISTRICT_ZONES.get(district_key, [])
        if zones:
            result["narp_zones"] = zones
            result["resolution_level"] = "district"
            result["zone_scope"] = (
                "District-level zone candidates only. This district spans multiple agro-climatic zones; an official taluk-level map is needed to select the correct zone."
                if len(zones) > 1 else
                "District-level official Karnataka NARP coverage. Confirm the exact taluk and farm conditions with the local KVK."
            )
    return result
