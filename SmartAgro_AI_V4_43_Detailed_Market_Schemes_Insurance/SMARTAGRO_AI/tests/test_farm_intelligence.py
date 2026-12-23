import unittest
from farm_intelligence import build_farmer_context, soil_test_summary

class FarmIntelligenceTests(unittest.TestCase):
    def test_missing_soil_data_is_not_fabricated(self):
        result = soil_test_summary(None)
        self.assertFalse(result['available'])
        self.assertIn('No soil test', result['message'])

    def test_soil_values_are_reported_without_fertilizer_dose(self):
        result = soil_test_summary({'ph': 5.1, 'n': 120, 'p': 18, 'k': None, 'created_at': '2026-01-01'})
        self.assertTrue(result['available'])
        self.assertEqual(result['values']['n'], 120.0)
        self.assertIsNone(result['values']['k'])
        self.assertIn('acidic', result['ph_interpretation'])
        self.assertIn('not a fertilizer recommendation', result['boundary'])

    def test_farmer_context_keeps_area_units_separate(self):
        result = build_farmer_context(
            {'name': 'Farmer', 'district': 'Mandya', 'state': 'Karnataka', 'language': 'kn'},
            [{'name': 'North', 'area': 2, 'unit': 'acre'}, {'name': 'South', 'area': 1, 'unit': 'hectare'}],
            pending_tasks=3,
        )
        self.assertEqual(result['farm_count'], 2)
        self.assertEqual(result['area_by_unit'], {'acre': 2.0, 'hectare': 1.0})
        self.assertEqual(result['pending_farm_tasks'], 3)
        self.assertIn('soil test', result['missing_context'])

if __name__ == '__main__':
    unittest.main()
