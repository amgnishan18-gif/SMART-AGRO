"""Verified Karnataka agricultural extension source registry.

This module routes farmers to official KVK/SAU evidence and exposes only
records whose scope is explicit. It does not claim that a trial variety is a
released recommendation for a particular village or invent a KVK contact.
"""
from datetime import date
import json
from pathlib import Path

_DATA_PATH = Path(__file__).resolve().parent / "data_templates" / "karnataka_official_agri_data.json"
try:
    OFFICIAL_DATA = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
except (OSError, ValueError):
    OFFICIAL_DATA = {"kvks": [], "uas_bengaluru_releases": [], "last_checked": None}

SOURCES = [
    {"name": "Karnataka Act 37 of 2025 — statutory agricultural university jurisdiction", "url": "https://kla.kar.nic.in/council/house/bills/155/19.pdf", "publisher": "Karnataka Legislature", "scope": "Section 3 territorial jurisdiction of UAS Bengaluru, Dharwad, Raichur and KSNUAHS; Section 3(2C) establishes UAS Mandya jurisdiction", "use": "Authoritative district-to-university routing; effective 24 April 2025."},
    {"name": "ICAR-ATARI Zone XI — official KVK locator", "url": "https://www.ataribengaluru.org/", "publisher": "ICAR-ATARI, Bengaluru", "scope": "Karnataka, Kerala and Lakshadweep KVK network; locator lists 33 Karnataka KVKs", "use": "Find the KVK serving the farmer's district and verify current contact details."},
    {"name": "ICAR — Karnataka KVK directory", "url": "https://icar.org.in/en/node/15049", "publisher": "Indian Council of Agricultural Research", "scope": "Official Karnataka KVK directory and host-organisation records", "use": "Verify KVK identity and institutional affiliation."},
    {"name": "UAS Bengaluru — KVK Bengaluru Rural", "url": "https://www.uasbangalore.edu.in/en/krishi-vigyan-kendra-bengaluru-rural/", "publisher": "University of Agricultural Sciences, Bengaluru", "scope": "Hadonahalli, Doddaballapura taluk, Bengaluru Rural", "use": "Local extension, soil and water testing, plant health clinic and expert contact."},
    {"name": "UAS Bengaluru — farm trials", "url": "https://www.uasbangalore.edu.in/en/farm-trials/", "publisher": "University of Agricultural Sciences, Bengaluru", "scope": "Published varietal and production-technology farm-trial records; not automatically district-wide release advice", "use": "Research evidence to discuss with the relevant KVK before seed purchase."},
    {"name": "UAS Dharwad — Breeder Seed Project", "url": "https://uasd.edu/en/bsp/", "publisher": "University of Agricultural Sciences, Dharwad", "scope": "Variety development, breeder seed and seed-quality mandate", "use": "Check official variety and seed availability through university/KVK channels."},
    {"name": "UAS Dharwad — seed farms", "url": "https://uasd.edu/en/seed-farms/", "publisher": "University of Agricultural Sciences, Dharwad", "scope": "Regional seed production and demonstrations", "use": "Verify current crop/season seed availability; the page is not a village-specific suitability certificate."},
    {"name": "UAS Dharwad — university jurisdiction and research", "url": "https://uasd.edu/en/", "publisher": "University of Agricultural Sciences, Dharwad", "scope": "Official university jurisdiction includes Bagalkot, Belagavi, Vijayapura, Dharwad, Gadag, Haveri and Uttara Kannada", "use": "Route northern Karnataka farmers to the relevant university/KVK network."},
    {"name": "UAS Raichur — Directorate of Extension and KVK network", "url": "https://uasraichur.karnataka.gov.in/305/", "publisher": "University of Agricultural Sciences, Raichur / Government of Karnataka", "scope": "University extension page identifies its KVK network and grassroots extension role", "use": "Route Raichur-region farmers to official extension and KVK contacts."},
    {"name": "ICAR-KVK Raichur", "url": "https://www.kvkraichur.org/", "publisher": "ICAR-Krishi Vigyan Kendra, UAS Raichur", "scope": "District extension, on-farm trials, demonstrations and crop advisory work", "use": "District-level extension reference for Raichur."},
    {"name": "Karnataka Sujala farmer guide", "url": "https://cms.sujala3lri.karnataka.gov.in/Media/Default/wdd/User%20manual/User%20guide%20for%20Farmers%20Ev-1.pdf", "publisher": "Government of Karnataka", "scope": "Agro-climatic zones, crops, package of practices, soil health and seed services", "use": "State farmer-service framework and crop/soil information."},
]

# Official locator page lists these district KVK locations. This is a routing
# index only; the live ICAR/ATARI directory remains the authority for contacts.
KARNATAKA_KVK_DISTRICTS = [
    "Bagalkot", "Ballari", "Belagavi", "Bengaluru Rural", "Bidar",
    "Chamarajanagar", "Chikkaballapura", "Chikkamagaluru", "Chitradurga",
    "Dakshina Kannada", "Davanagere", "Dharwad", "Gadag", "Hassan",
    "Haveri", "Kalaburagi", "Kodagu", "Kolar", "Koppal", "Mandya",
    "Mysuru", "Raichur", "Ramanagara", "Shivamogga", "Tumakuru", "Udupi",
    "Uttara Kannada", "Vijayapura", "Yadgir"
]

# Published UAS Bengaluru farm-trial entries. Explicitly marked TRIAL so they
# cannot be mistaken for a released variety recommendation in every district.
UAS_BENGALURU_TRIALS = [
    {"crop": "Paddy", "variety": "KRH-11", "trial_type": "Paddy hybrid", "zone": "6", "status": "Published farm-trial record — confirm release and local suitability with KVK"},
    {"crop": "Finger millet (Ragi)", "variety": "ML-322", "trial_type": "Varietal trial", "zone": "5", "status": "Published farm-trial record — confirm release and local suitability with KVK"},
    {"crop": "Little millet", "variety": "GPUL-11", "trial_type": "Varietal trial", "zone": "5 and 6", "status": "Published farm-trial record — confirm release and local suitability with KVK"},
    {"crop": "Proso millet", "variety": "GPUP-32", "trial_type": "Varietal trial", "zone": "5 and 6", "status": "Published farm-trial record — confirm release and local suitability with KVK"},
    {"crop": "Sunflower", "variety": "KBSH-85", "trial_type": "Hybrid trial", "zone": "5 and 6", "status": "Published farm-trial record — confirm release and local suitability with KVK"},
]


def _norm(value):
    return " ".join(str(value or "").strip().lower().replace("-", " ").split())


def karnataka_local_guidance(district="", taluk="", village="", crop="", season="", soil="", water=""):
    district_text = str(district or "").strip()
    district_norm = _norm(district_text)
    district_aliases = {
        "belgaum": "belagavi", "bijapur": "vijayapura", "gulbarga": "kalaburagi", "bagalkote": "bagalkot",
        "chikballapur": "chikkaballapura", "chikkaballapur": "chikkaballapura",
        "shimoga": "shivamogga", "bangalore rural": "bengaluru rural",
        "bangalore": "bengaluru urban", "doddaballapur": "bengaluru rural",
        "doddaballapura": "bengaluru rural",
    }
    taluk_norm = _norm(taluk)
    village_norm = _norm(village)
    taluk_to_district = {
        "doddaballapur": "bengaluru rural", "doddaballapura": "bengaluru rural",
        "nelamangala": "bengaluru rural", "devanahalli": "bengaluru rural",
        "hosakote": "bengaluru rural", "hoskote": "bengaluru rural",
        "channapatna": "ramanagara", "kanakapura": "ramanagara",
        "magadi": "ramanagara", "ramanagara": "ramanagara",
    }
    district_norm = district_aliases.get(district_norm, district_norm)
    if not district_norm or district_norm in {"gps location", "current location", "unknown"}:
        district_norm = taluk_to_district.get(taluk_norm, "") or taluk_to_district.get(village_norm, "")
    if district_norm not in {_norm(d) for d in KARNATAKA_KVK_DISTRICTS} and taluk_norm in taluk_to_district:
        district_norm = taluk_to_district[taluk_norm]
    matched = next((d for d in KARNATAKA_KVK_DISTRICTS if _norm(d) == district_norm), None)
    # Statutory university jurisdiction under Karnataka Act 37 of 2025,
    # effective 24 April 2025. Section 3(2C) gives UAS Mandya jurisdiction
    # notwithstanding the other listed jurisdictions, including Kodagu.
    university_districts = {
        "UAS Bengaluru": {"kolar", "chikkaballapura", "bengaluru rural", "bengaluru urban", "ramanagara", "tumakuru"},
        "UAS Dharwad": {"bagalkot", "belagavi", "dharwad", "vijayapura", "gadag", "haveri", "uttara kannada"},
        "UAS Raichur": {"bidar", "kalaburagi", "yadgir", "koppal", "ballari", "vijayanagara", "raichur"},
        "KSNUAHS Shivamogga": {"shivamogga", "chikkamagaluru", "udupi", "dakshina kannada", "davanagere", "chitradurga"},
        "UAS Mandya": {"mandya", "hassan", "mysuru", "chamarajanagar", "kodagu"},
    }
    university_for_district = next((name for name, districts in university_districts.items() if district_norm in districts), None)
    dharwad_jurisdiction = university_districts["UAS Dharwad"]
    raichur_extension_network = university_districts["UAS Raichur"]
    bengaluru_jurisdiction = university_districts["UAS Bengaluru"]
    if matched:
        kvk_status = "District matched to a Karnataka KVK location in the ICAR-ATARI Zone XI directory. Open the official locator to confirm the exact taluk coverage, current office contact and advisory availability."
        kvk_name = "Krishi Vigyan Kendra — " + matched
    else:
        kvk_status = "District not matched confidently. Use the official ICAR-ATARI locator and select the correct district; do not assume the nearest KVK serves this village."
        kvk_name = "District KVK not yet verified"
    crop_norm = _norm(crop)
    aliases = {"ragi": "finger millet", "rice": "paddy", "paddy": "paddy", "chickpea": "bengal gram", "gram": "bengal gram", "pigeonpea": "pigeon pea", "jowar": "sorghum"}
    search_crop = aliases.get(crop_norm, crop_norm)
    crop_matches = lambda rows: [x for x in rows if search_crop and (search_crop in _norm(x.get("crop", "")) or _norm(x.get("crop", "")) in search_crop)]
    trials = crop_matches(UAS_BENGALURU_TRIALS) if university_for_district == "UAS Bengaluru" else []
    released = crop_matches(OFFICIAL_DATA.get("uas_bengaluru_releases", [])) if university_for_district == "UAS Bengaluru" else []
    dharwad_seed_evidence = crop_matches(OFFICIAL_DATA.get("uas_dharwad_breeder_seed_evidence", [])) if university_for_district == "UAS Dharwad" else []
    raichur_registered = crop_matches(OFFICIAL_DATA.get("uas_raichur_registered_varieties", [])) if university_for_district == "UAS Raichur" else []
    contact_district_aliases = {"bagalkot": "bagalkote", "koppal": "koppala", "bellary": "ballari", "belgaum": "belagavi", "bijapur": "vijayapura", "gulbarga": "kalaburagi", "shimoga": "shivamogga"}
    contact_lookup_norm = contact_district_aliases.get(district_norm, district_norm)
    district_kvks = [x for x in OFFICIAL_DATA.get("kvks", []) if contact_lookup_norm and _norm(x.get("district")) == contact_lookup_norm]
    regional_crop_focus = []
    regional_crop_source = ""
    if university_for_district == "UAS Dharwad":
        regional_crop_focus = ["Sorghum", "Cotton", "Rice", "Pulses", "Chilli", "Sugarcane", "Groundnut", "Sunflower", "Wheat", "Safflower"]
        regional_crop_source = "UAS Dharwad official university overview; regional crop list, not a village-level ranking."
    elif university_for_district == "UAS Raichur":
        regional_crop_focus = ["Paddy", "Cotton", "Sunflower", "Groundnut", "Bengal gram", "Sorghum", "Horticultural crops"]
        regional_crop_source = "ICAR-KVK Raichur institutional profile; focus crops, not a village-level ranking."
    if trials:
        variety_note = "A matching UAS Bengaluru farm-trial record was found. It is research/trial evidence only, not proof that the variety is released, available or recommended for this village. Ask the local KVK to confirm current release status, agro-climatic zone, sowing window and certified seed source before buying."
    elif released:
        variety_note = "A UAS Bengaluru university-listed released variety record matches this crop. This is release evidence, not proof of local suitability or current certified-seed stock. Confirm zone, sowing window and availability with the serving KVK."
    elif dharwad_seed_evidence:
        variety_note = "UAS Dharwad breeder-seed production evidence matches this crop. This is not a current stock list or a village-specific recommendation. Confirm the current released variety, agro-climatic zone and certified seed availability with the serving KVK."
    elif raichur_registered:
        variety_note = "A UAS Raichur PPV&FRA registered-variety record matches this crop. Registration is not proof of local suitability or seed availability. Ask the serving KVK for the current package of practices and certified seed source."
    elif university_for_district:
        variety_note = f"No matching crop-variety record is currently bundled for {university_for_district}. This is a data-coverage limitation, not evidence that no suitable variety exists. Request the latest crop/season/zone-specific release list from the serving KVK or university."
    else:
        variety_note = "University jurisdiction could not be resolved from the supplied district. Confirm the district and taluk, then request the current crop/season-specific released-variety list from the serving KVK."
    missing = [label for label, value in [("village", village), ("taluk", taluk), ("district", district), ("crop", crop), ("season/sowing window", season), ("soil type or soil-test report", soil), ("water availability", water)] if not str(value or "").strip()]
    return {
        "location": {"village": village or "Not provided", "taluk": taluk or "Not provided", "district": district_text or "Not provided", "state": "Karnataka"},
        "kvk_routing": {"status": kvk_status, "suggested_kvk": kvk_name, "district_kvks": district_kvks, "directory_checked": OFFICIAL_DATA.get("last_checked"), "official_locator": "https://www.ataribengaluru.org/", "icar_directory": "https://icar.org.in/en/node/15049"},
        "university_routing": (f"{university_for_district} statutory territorial jurisdiction under Karnataka Act 37 of 2025 — confirm the serving KVK and taluk coverage" if university_for_district else "University jurisdiction not resolved from the supplied district; confirm district/taluk and use the official KVK locator"),
        "university_jurisdiction_source": "Karnataka Universities of Agricultural Sciences (Amendment) Act, 2025, Act 37 of 2025, Section 3; effective 24 April 2025.",
        "university_jurisdiction_name": university_for_district or "Unresolved",
        "crop_context": {"crop": crop or "Not provided", "season": season or "Not provided", "soil": soil or "Not provided", "water": water or "Not provided"},
        "verified_variety_evidence": trials,
        "official_released_varieties": released,
        "uas_dharwad_breeder_seed_evidence": dharwad_seed_evidence,
        "uas_raichur_registered_varieties": raichur_registered,
        "regional_crop_focus": regional_crop_focus,
        "regional_crop_focus_scope": regional_crop_source or "No district-specific crop-focus list bundled for this district; request the local KVK package of practices.",
        "seed_decision": variety_note,
        "farmer_next_steps": [
            "Open the official KVK locator and confirm which KVK serves this taluk and village.",
            "Ask the KVK for the latest released varieties for this crop, season and agro-climatic zone; request the recommendation year and official package-of-practices reference.",
            "Before buying, verify certified-seed tag, variety name, lot number, germination, test/validity date and seller bill.",
            "Match sowing window and crop duration to the field's actual water availability and the latest local weather advisory.",
            "If no soil test is available, arrange one through a KVK or recognised soil laboratory before deciding fertiliser or amendments."
        ],
        "missing_information": missing,
        "official_sources": SOURCES + [
            {"name": "UAS Dharwad — Seed Farms and breeder seed varieties", "url": OFFICIAL_DATA.get("uas_dharwad_source", "https://uasd.edu/en/seed-farms/"), "publisher": "University of Agricultural Sciences, Dharwad", "scope": "Crop-wise breeder seed production examples at university seed farms; not a current stock list", "use": "Identify varieties documented in university breeder-seed production and confirm current stock and local fit."},
            {"name": "UAS Raichur — PPV&FRA registered varieties", "url": OFFICIAL_DATA.get("uas_raichur_source", "https://uasraichur.karnataka.gov.in/365/ipr-cell-and-abi-unit/kn"), "publisher": "University of Agricultural Sciences, Raichur", "scope": "University varieties registered under PPV&FRA with registration numbers and grant dates; registration is not by itself a seed-stock or local-suitability statement", "use": "Verify variety identity and registration; ask KVK for local crop package and certified seed availability."},
            {"name": "ICAR Telephone Directory 2026 — Karnataka KVK heads and contacts", "url": OFFICIAL_DATA.get("kvk_directory_source", "https://www.icar.gov.in/sites/default/files/Circulars/ICAR-Telephone-Directory-2026-1.pdf"), "publisher": "Indian Council of Agricultural Research", "scope": "Karnataka KVK head, phone and email directory; pp. 179–180", "use": "District-level extension contact; verify taluk coverage before relying on it."},
            {"name": "UAS Bengaluru — varieties/hybrids released 2016-17 to 2025-26", "url": OFFICIAL_DATA.get("uas_release_source", "https://www.uasbangalore.edu.in/wp-content/uploads/2026/08/List-of-Crop-Varieties-10-years-E.pdf"), "publisher": "University of Agricultural Sciences, Bengaluru", "scope": "57 university-listed released varieties/hybrids; does not establish local suitability or seed availability", "use": "Check release status and request current district-specific seed advice from KVK."}
        ],
        "official_data_status": {"last_checked": OFFICIAL_DATA.get("last_checked"), "kvk_records": len(OFFICIAL_DATA.get("kvks", [])), "uas_release_records": len(OFFICIAL_DATA.get("uas_bengaluru_releases", [])), "uas_dharwad_seed_records": len(OFFICIAL_DATA.get("uas_dharwad_breeder_seed_evidence", [])), "uas_raichur_registered_records": len(OFFICIAL_DATA.get("uas_raichur_registered_varieties", [])), "refresh_mode": "Monthly GitHub Actions refresh; last successful official-source snapshot is bundled with the app."},
        "evidence_policy": "Official institutional source links and published trial entries are shown separately from AI reasoning. A KVK directory match is not a farm visit or a personalised agronomist approval. No pesticide dose, seed rate or fertiliser dose is generated without the applicable current official package and field evidence.",
        "recommendation_scope": "District and taluk routing narrows the extension contact; it does not prove a specific village's soil, rainfall, microclimate or seed suitability. Exact field recommendations require current KVK/SAU confirmation and field measurements.",
        "local_contact_note": (("The ICAR 2026 directory lists the following contact(s) for the resolved district. This is district-level routing; call to confirm exact village/taluk service coverage." if district_kvks else "No district contact could be resolved from the saved location. Enter district and taluk manually or use the official ICAR-ATARI locator.")),
        "checked_date": date.today().isoformat(),
    }
