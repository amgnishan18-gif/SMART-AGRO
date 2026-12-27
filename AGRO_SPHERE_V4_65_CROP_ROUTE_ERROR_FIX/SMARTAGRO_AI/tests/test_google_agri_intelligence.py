import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import google_agri_intelligence as google_agri


def test_official_source_domains_are_marked():
    sources = google_agri._safe_sources({"groundingChunks": [
        {"web": {"uri": "https://uasbangalore.edu.in/advisory.pdf", "title": "UAS advisory"}},
        {"web": {"uri": "https://example.com/blog", "title": "Blog"}},
    ]})
    assert sources[0]["official_domain"] is True
    assert sources[1]["official_domain"] is False


def test_missing_gemini_key_fails_gracefully():
    with patch.dict("os.environ", {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False):
        result = google_agri.grounded_crop_candidates({"state": "Karnataka"}, ["Ragi"])
    assert result["status"] == "not_configured"
    assert result["candidates"] == []


def test_official_recommendation_requires_exact_location_and_verified_flag(tmp_path, monkeypatch):
    import pathlib
    module_file = pathlib.Path(google_agri.__file__)
    data_path = module_file.parent / "data_templates" / "india_official_crop_recommendations.json"
    original = data_path.read_text(encoding="utf-8")
    try:
        data_path.write_text(json.dumps({"recommendations": [{
            "verified": True, "state": "Karnataka", "district": "Mandya", "taluk": "Maddur",
            "season": "Kharif", "soil_types": ["Red soil"], "crop_category": "Cereals & millets",
            "crops": ["Ragi"], "source_title": "UAS advisory",
            "source_url": "https://uasbangalore.edu.in/advisory.pdf"
        }]}), encoding="utf-8")
        context = {"state": "Karnataka", "district": "Mandya", "taluk": "Maddur", "season": "Kharif",
                   "soil_type": "Red soil", "crop_category": "Cereals & millets"}
        match = google_agri.find_official_crop_recommendations(context, ["Ragi", "Maize"])
        assert match["status"] == "official_verified"
        assert match["candidates"][0]["name"] == "Ragi"
        context["district"] = "Mysuru"
        assert google_agri.find_official_crop_recommendations(context, ["Ragi"])["status"] == "not_found"
    finally:
        data_path.write_text(original, encoding="utf-8")
