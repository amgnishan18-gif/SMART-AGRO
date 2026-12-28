import json
from pathlib import Path
from google_agri_intelligence import official_institutions_for_state

def test_india_directory_has_multiple_states():
    assert official_institutions_for_state("Karnataka")
    assert official_institutions_for_state("Tamil Nadu")
    assert official_institutions_for_state("Assam")

def test_unknown_state_returns_empty():
    assert official_institutions_for_state("Atlantis") == []

def test_directory_is_not_mislabelled_as_recommendations():
    root = Path(__file__).resolve().parents[1]
    directory = json.loads((root / "data_templates/india_agricultural_university_directory.json").read_text())
    records = json.loads((root / "data_templates/india_official_crop_recommendations.json").read_text())
    assert directory["states"]["Karnataka"]
    assert records["recommendations"] == []
