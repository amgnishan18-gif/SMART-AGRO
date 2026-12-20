import unittest
from karnataka_agri_knowledge import karnataka_local_guidance

class KarnatakaGuidanceTests(unittest.TestCase):
    def test_district_alias_and_kvk_routing(self):
        data = karnataka_local_guidance(district="Belgaum", taluk="Dharwad", village="Test village")
        self.assertIn("Belagavi", data["kvk_routing"]["suggested_kvk"])
        self.assertIn("UAS Dharwad", data["university_routing"])

    def test_ragi_trial_is_labelled_as_trial_not_recommendation(self):
        data = karnataka_local_guidance(district="Mandya", crop="Ragi")
        self.assertEqual(data["verified_variety_evidence"][0]["variety"], "ML-322")
        self.assertIn("trial record", data["verified_variety_evidence"][0]["status"].lower())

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
    result = karnataka_local_guidance(district="Mandya", crop="Ragi")
    releases = result["official_released_varieties"]
    assert any(x["variety"] == "GPU-101" and x["year"] == "2025-26" for x in releases)
    assert result["official_data_status"]["uas_release_records"] == 57


def test_ua_dharwad_and_raichur_records_have_distinct_evidence_labels():
    dharwad = karnataka_local_guidance(district="Dharwad", crop="Wheat")
    assert any(x["variety"] == "UAS-304" for x in dharwad["uas_dharwad_breeder_seed_evidence"])
    raichur = karnataka_local_guidance(district="Raichur", crop="Pigeon pea")
    assert any(x["variety"] == "GRG-152 (Bheema)" for x in raichur["uas_raichur_registered_varieties"])
    assert "registration_no" in raichur["uas_raichur_registered_varieties"][0]
