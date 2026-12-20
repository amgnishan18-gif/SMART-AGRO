import unittest
from farmer_decision_engine import (
    village_context, soil_actions, seed_plan, rotation_plan,
    intercropping_plan, climate_field_actions, pest_risk_screen,
    farmer_language_note,
)

class FarmerDecisionEngineTests(unittest.TestCase):
    def test_village_context_marks_missing_data(self):
        c = village_context({'village':'A','district':'B','state':'Karnataka','area':2,'unit':'acre'}, None)
        self.assertIn('soil type', c['information_to_add'])
        self.assertEqual(c['farm_location'], 'A, B, Karnataka')

    def test_soil_missing_does_not_invent_dose(self):
        r = soil_actions(None)
        self.assertFalse(any('kg/acre' in x for x in r['what_to_do']))
        self.assertIn('No nutrient deficiency', r['limit'])

    def test_seed_selection_does_not_invent_variety(self):
        r = seed_plan('Rice','Kharif','Clay','Rainfed','Mandya')
        self.assertIn('will not invent', r['recommended_decision'])
        self.assertGreaterEqual(len(r['seed_purchase_checklist']), 5)

    def test_rotation_detects_same_family(self):
        r = rotation_plan('Tomato','Chilli')
        self.assertEqual(r['screening_status'], 'Limited rotation break')

    def test_unknown_intercrop_is_flagged(self):
        r = intercropping_plan('Rice','Tomato',1)
        self.assertIn('No verified compatibility', r['compatibility_screen'])

    def test_weather_missing_is_clear(self):
        self.assertEqual(climate_field_actions(None)['status'], 'Weather unavailable')

    def test_pest_risk_uses_field_observation(self):
        r = pest_risk_screen('Tomato', scouting_percent=25)
        self.assertEqual(r['screening_level'], 'High field-observation concern')
        self.assertIn('not a confirmed diagnosis', r['important_safety'])

    def test_kannada_language_note(self):
        self.assertEqual(farmer_language_note('kn')['language'], 'Kannada')

if __name__ == '__main__':
    unittest.main()
