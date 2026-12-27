import unittest
from karnataka_agri_knowledge import karnataka_local_guidance

class KarnatakaGuidanceTests(unittest.TestCase):
    def test_district_alias_and_kvk_routing(self):
        data = karnataka_local_guidance(district="Belgaum", taluk="Dharwad", village="Test village")
        self.assertIn("Belagavi", data["kvk_routing"]["suggested_kvk"])
        self.assertIn("UAS Dharwad", data["university_routing"])

    def test_mandya_uses_its_own_university_not_bengaluru_trial_data(self):
        data = karnataka_local_guidance(district="Mandya", crop="Ragi")
        self.assertEqual(data["university_jurisdiction_name"], "UAS Mandya")
        self.assertEqual(data["verified_variety_evidence"], [])
        self.assertEqual(data["official_released_varieties"], [])
        self.assertIn("data-coverage limitation", data["seed_decision"])

    def test_unknown_district_does_not_invent_kvk(self):
        data = karnataka_local_guidance(district="Unknown place")
        self.assertEqual(data["kvk_routing"]["suggested_kvk"], "District KVK not yet verified")

    def test_official_sources_are_present(self):
        data = karnataka_local_guidance(district="Raichur")
        urls = [x["url"] for x in data["official_sources"]]
        self.assertIn("https://www.ataribengaluru.org/", urls)
        self.assertIn("https://www.kvkraichur.org/", urls)
        self.assertIn("UAS Raichur", data["university_routing"])

if __name__ == "__main__":
    unittest.main()


def test_official_kvk_contacts_are_loaded_for_district():
    result = karnataka_local_guidance(district="Mandya", taluk="Maddur", village="Test village")
    contacts = result["kvk_routing"]["district_kvks"]
    assert len(contacts) == 1
    assert contacts[0]["name"] == "Mandya"
    assert contacts[0]["email"] == "kvkmandya@gmail.com"


def test_multiple_kvks_are_not_collapsed_to_one_for_belagavi():
    result = karnataka_local_guidance(district="Belgaum")
    names = {x["name"] for x in result["kvk_routing"]["district_kvks"]}
    assert names == {"Belagavi I", "Belagavi II"}


def test_official_uas_released_varieties_are_separate_from_trials():
    result = karnataka_local_guidance(district="Bengaluru Rural", crop="Ragi")
    releases = result["official_released_varieties"]
    assert any(x["variety"] == "GPU-101" and x["year"] == "2025-26" for x in releases)
    assert result["official_data_status"]["uas_release_records"] == 57


def test_ua_dharwad_and_raichur_records_have_distinct_evidence_labels():
    dharwad = karnataka_local_guidance(district="Dharwad", crop="Wheat")
    assert any(x["variety"] == "UAS-304" for x in dharwad["uas_dharwad_breeder_seed_evidence"])
    raichur = karnataka_local_guidance(district="Raichur", crop="Pigeon pea")
    assert any(x["variety"] == "GRG-152 (Bheema)" for x in raichur["uas_raichur_registered_varieties"])
    assert "registration_no" in raichur["uas_raichur_registered_varieties"][0]


def test_doddaballapur_taluk_routes_to_bengaluru_rural_kvk():
    result = karnataka_local_guidance(district="GPS location", taluk="Doddaballapura")
    assert result["kvk_routing"]["suggested_kvk"] == "Krishi Vigyan Kendra — Bengaluru Rural"
    assert any(x["name"] == "Bengaluru Rural" for x in result["kvk_routing"]["district_kvks"])
    assert "UAS Bengaluru" in result["university_routing"]


def test_doddaballapur_place_fallback_when_district_and_taluk_missing():
    result = karnataka_local_guidance(district="", taluk="", village="Doddaballapur")
    assert result["kvk_routing"]["district_kvks"][0]["district"] == "Bengaluru Rural"


def test_legacy_district_alias_is_used_for_official_contact_lookup():
    result = karnataka_local_guidance(district="Bagalkote")
    assert any(x["district"] == "Bagalkote" for x in result["kvk_routing"]["district_kvks"])


def test_2025_act_university_jurisdictions_cover_all_31_district_entries():
    expected = {
        "UAS Bengaluru": ["Kolar", "Chikkaballapura", "Bengaluru Rural", "Bengaluru Urban", "Ramanagara", "Tumakuru"],
        "UAS Dharwad": ["Bagalkot", "Belagavi", "Dharwad", "Vijayapura", "Gadag", "Haveri", "Uttara Kannada"],
        "UAS Raichur": ["Bidar", "Kalaburagi", "Yadgir", "Koppal", "Ballari", "Vijayanagara", "Raichur"],
        "KSNUAHS Shivamogga": ["Shivamogga", "Chikkamagaluru", "Udupi", "Dakshina Kannada", "Davanagere", "Chitradurga"],
        "UAS Mandya": ["Mandya", "Hassan", "Mysuru", "Chamarajanagar", "Kodagu"],
    }
    seen = []
    for university, districts in expected.items():
        for district in districts:
            result = karnataka_local_guidance(district=district)
            assert result["university_jurisdiction_name"] == university, district
            seen.append(district)
    assert len(seen) == 31
    assert len({x.lower() for x in seen}) == 31


def test_university_evidence_is_not_leaked_across_jurisdictions():
    mandya = karnataka_local_guidance(district="Mandya", crop="Ragi")
    raichur = karnataka_local_guidance(district="Raichur", crop="Pigeon pea")
    bengaluru = karnataka_local_guidance(district="Bengaluru Rural", crop="Ragi")
    assert not mandya["official_released_varieties"]
    assert not mandya["uas_raichur_registered_varieties"]
    assert raichur["uas_raichur_registered_varieties"]
    assert not raichur["official_released_varieties"]
    assert bengaluru["official_released_varieties"]
    assert not bengaluru["uas_raichur_registered_varieties"]


def test_koppal_alias_matches_official_koppala_kvk_contact():
    result = karnataka_local_guidance(district="Koppal", crop="Sorghum")
    assert result["university_jurisdiction_name"] == "UAS Raichur"
    assert any(x["district"] == "Koppala" for x in result["kvk_routing"]["district_kvks"])
