import json
from pathlib import Path
from scripts.validate_official_crop_registry import validate, official_url

ROOT=Path(__file__).resolve().parents[1]

def test_registry_empty_is_valid():
    data=json.loads((ROOT/"data_templates/india_official_crop_recommendations.json").read_text())
    assert validate(data)==[]

def test_rejects_non_official_source():
    rec={"state":"Karnataka","district":"X","season":"Kharif","crops":["Ragi"],
         "source_title":"Official advisory","source_url":"https://example.com/a.pdf",
         "publication_date":"2026-05-01","verified_date":"2026-12-27","verified_by":"Reviewer",
         "evidence_excerpt":"This official publication recommends ragi for the district.",
         "pages":[3],"verified":True}
    assert not official_url(rec["source_url"])
    assert any("official" in x.lower() for x in validate({"recommendations":[rec]}))

def test_rejects_unverified_and_unknown_crop():
    rec={"state":"Karnataka","district":"X","season":"Kharif","crops":["Imaginary crop"],
         "source_title":"Official advisory","source_url":"https://uasd.edu/a.pdf",
         "publication_date":"2026-05-01","verified_date":"2026-12-27","verified_by":"Reviewer",
         "evidence_excerpt":"This official publication recommends an appropriate crop for the district.",
         "pages":[3],"verified":False}
    errors=validate({"recommendations":[rec]})
    assert any("verified must be true" in x for x in errors)
    assert any("not in the application's crop catalogue" in x for x in errors)
