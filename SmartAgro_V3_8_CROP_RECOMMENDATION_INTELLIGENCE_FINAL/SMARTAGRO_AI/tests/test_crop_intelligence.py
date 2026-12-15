"""Focused tests for the V3.8 crop recommendation intelligence."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import app


class CropRecommendationIntelligenceTests(unittest.TestCase):
    def test_returns_up_to_eight_ranked_crop_names(self):
        rows = app.recommend({
            "soil": "Red", "season": "Kharif", "water": "Low",
            "ph": 6.2, "n": 55, "p": 30, "k": 30,
            "temp": 27, "humidity": 65, "expected_rainfall": 450
        }, 8)
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows, sorted(rows, key=lambda x: (x["score"], x["crop"]), reverse=True))
        self.assertTrue(all(isinstance(row["crop"], str) and row["crop"] for row in rows))

    def test_crop_profile_contains_growing_guidance(self):
        rows = app.recommend({"soil":"Red","season":"Kharif","water":"Low"}, 8)
        ragi = next(row for row in rows if row["crop"] == "Ragi")
        self.assertIn("irrigation", ragi)
        self.assertIn("sowing_window", ragi)
        self.assertIn("nutrients", ragi)
        self.assertIn("pests", ragi)
        self.assertIn("ph_range", ragi)
        self.assertIn("water_mm", ragi)

    def test_ph_and_seasonal_rainfall_affect_fit(self):
        base = {"soil":"Alluvial","season":"Kharif","water":"High"}
        normal = next(x for x in app.recommend({**base,"ph":6.2,"expected_rainfall":1500},12) if x["crop"]=="Rice")
        poor = next(x for x in app.recommend({**base,"ph":9.5,"expected_rainfall":100},12) if x["crop"]=="Rice")
        self.assertGreater(normal["score"], poor["score"])

    def test_market_summary_uses_provider_records_only(self):
        rows = [
            {"commodity":"Rice","market":"A","district":"D1","state":"Karnataka","arrival_date":"2026-12-01","min_price":"2000","max_price":"2500","modal_price":"2300"},
            {"commodity":"Rice","market":"B","district":"D2","state":"Karnataka","arrival_date":"2026-12-02","min_price":"2100","max_price":"2600","modal_price":"2400"},
        ]
        summary = app.market_summary_for_crop(rows, "Rice")
        self.assertEqual(summary["min_price"], 2000)
        self.assertEqual(summary["max_price"], 2600)
        self.assertEqual(summary["modal_price"], 2350)
        self.assertEqual(summary["record_count"], 2)
        self.assertIsNone(app.market_summary_for_crop([], "Rice"))

    def test_recommendation_template_is_text_only(self):
        source = open(os.path.join(os.path.dirname(__file__), "..", "app.py"), encoding="utf-8").read()
        start = source.index('body=r"""', source.index('def recommend_page'))
        end = source.index('"""\n    return render_template_string', start)
        template = source[start + len('body=r"""'):end]
        self.assertNotIn("<img", template.lower())
        self.assertIn("Recommend up to 8 crops", template)


if __name__ == "__main__":
    unittest.main()
