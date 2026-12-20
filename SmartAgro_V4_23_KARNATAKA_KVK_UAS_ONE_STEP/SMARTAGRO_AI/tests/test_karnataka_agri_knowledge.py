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
