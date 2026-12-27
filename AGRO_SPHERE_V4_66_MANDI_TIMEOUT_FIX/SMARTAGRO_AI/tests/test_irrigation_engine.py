import unittest
from irrigation_engine import estimate_irrigation

class IrrigationEngineTests(unittest.TestCase):
    def test_drip_volume_uses_area_and_effective_rainfall(self):
        result = estimate_irrigation("Maize", 1, "hectare", 300, "drip")
        self.assertTrue(result["available"])
        self.assertEqual(result["reference_low_mm"], 500)
        self.assertEqual(result["reference_high_mm"], 800)
        self.assertEqual(result["effective_rainfall_mm"], 240)
        self.assertGreater(result["gross_volume_m3"], result["net_volume_m3"])

    def test_surface_irrigation_less_efficient_than_drip(self):
        drip = estimate_irrigation("Rice", 2, "acre", 400, "drip")
        surface = estimate_irrigation("Rice", 2, "acre", 400, "surface")
        self.assertGreater(surface["gross_volume_m3"], drip["gross_volume_m3"])

    def test_unknown_crop_does_not_guess(self):
        result = estimate_irrigation("Imaginary crop", 1, "acre", 100, "drip")
        self.assertFalse(result["available"])

    def test_invalid_inputs_are_rejected(self):
        self.assertFalse(estimate_irrigation("Rice", 1, "acre", -1)["available"])
        self.assertFalse(estimate_irrigation("Rice", 1, "unknown", 100)["available"])
        self.assertFalse(estimate_irrigation("Rice", 1, "acre", 100, effective_rainfall_fraction=1.2)["available"])
        self.assertFalse(estimate_irrigation("Rice", 1, "acre", 100, method="unknown system")["available"])

    def test_crop_and_irrigation_aliases_are_normalized(self):
        paddy = estimate_irrigation("Paddy rice", 1, "acre", 100, "drip irrigation")
        rice = estimate_irrigation("Rice", 1, "acre", 100, "drip")
        self.assertTrue(paddy["available"])
        self.assertEqual(paddy["gross_volume_m3"], rice["gross_volume_m3"])

    def test_custom_effective_rainfall_fraction_is_applied(self):
        result = estimate_irrigation("Maize", 1, "hectare", 300, "drip", 0.5)
        self.assertTrue(result["available"])
        self.assertEqual(result["effective_rainfall_mm"], 150.0)
        self.assertIn("50%", result["source_note"])

if __name__ == "__main__": unittest.main()
