"""Smoke tests. Run with: python -m unittest discover -s tests"""
import os, sys, tempfile, unittest, re
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import app as smartagro

class SmartAgroSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        smartagro.DB_PATH = os.path.join(cls.tmp.name, "test.db")
        smartagro.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        with smartagro.app.app_context(): smartagro.init_db()

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def setUp(self):
        if os.path.exists(smartagro.DB_PATH): os.remove(smartagro.DB_PATH)
        with smartagro.app.app_context(): smartagro.init_db()
        self.client = smartagro.app.test_client()

    def csrf(self, page):
        response = self.client.get(page)
        self.assertEqual(response.status_code, 200, page)
        match = re.search(rb'name="_csrf" value="([^"]+)"', response.data)
        self.assertIsNotNone(match, page)
        return match.group(1).decode()

    def register(self):
        token = self.csrf('/register')
        response = self.client.post('/register', data={"_csrf":token,"name":"Test Farmer","email":"farmer@example.test","password":"StrongPass123","confirm":"StrongPass123","state":"Karnataka"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)

    def test_public_and_pwa_routes(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(self.client.get('/manifest.json').status_code, 200)
        self.assertEqual(self.client.get('/service-worker.js').status_code, 200)
        self.assertEqual(self.client.get('/static/icon.svg').status_code, 200)

    def test_crop_photo_api_is_exact_and_never_substitutes(self):
        response = self.client.get('/api/crop-image/rice')
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload['status'], 'not_found')
        self.assertIsNone(payload['image_url'])
        unknown = self.client.get('/api/crop-image/not-a-real-crop')
        self.assertEqual(unknown.status_code, 404)

    def test_crop_library_page_lists_all_catalogue_entries(self):
        self.register()
        response = self.client.get('/crop-library')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'133', response.data)
        self.assertIn(b'Photo pending', response.data)

    def test_registration_and_navigation(self):
        self.register()
        for path in ['/dashboard','/farms','/recommendation','/crop/compare','/crop/simulator','/health-journal','/calendar','/profit-calculator','/irrigation','/fertilizer','/pest-risk','/harvest-planner','/assistant','/weather','/crop-doctor','/community','/reports','/settings','/seed-selection','/crop-rotation','/intercropping','/weed-detection','/yield-prediction','/market-prices','/government-schemes','/storage','/digital-twin','/climate-risk','/insurance','/satellite-mapping','/groundwater','/district-history','/crop-locations']:
            response = self.client.get(path)
            self.assertIn(response.status_code, (200, 302), path)

    def test_advanced_workspaces_and_scenario_tools(self):
        self.register()
        for path in ['/modules/weeds','/digital-twin','/climate-risk','/insurance','/government-schemes','/market-prices','/yield-prediction']:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)

        token = self.csrf('/digital-twin')
        response = self.client.post('/digital-twin', data={
            "_csrf": token, "area": "2", "temp": "29",
            "water": "70", "soil": "65", "nutrient": "60"
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Scenario dashboard", response.data)

        token = self.csrf('/insurance')
        response = self.client.post('/insurance', data={
            "_csrf": token, "state": "Karnataka", "crop": "Ragi",
            "season": "Kharif", "land": "2", "farmer_type": "Owner cultivator"
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Application checklist", response.data)

    def test_farms_crud_and_satellite_plot_mapping(self):
        self.register()
        token = self.csrf('/farms')
        response = self.client.post('/farms', data={
            "_csrf": token, "name": "Test Plot", "state": "Karnataka",
            "district": "Mandya", "area": "2.5", "unit": "acre",
            "soil": "Red", "water": "Moderate"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Test Plot", response.data)

        token = self.csrf('/satellite-mapping')
        feature = {
            "type": "Feature", "properties": {},
            "geometry": {"type": "Polygon", "coordinates": [[[76.0, 12.0], [76.001, 12.0], [76.001, 12.001], [76.0, 12.001], [76.0, 12.0]]]}
        }
        response = self.client.post('/satellite-mapping', data={
            "_csrf": token, "farm_id": "1", "plot_name": "North field",
            "geojson": __import__('json').dumps(feature)
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"North field", response.data)

        token = self.csrf('/farms')
        response = self.client.post('/farms/1/delete', data={"_csrf": token}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No farms registered yet", response.data)

    def test_storage_and_planning_save(self):
        self.register()
        token = self.csrf('/storage')
        response = self.client.post('/storage', data={"_csrf":token,"crop":"Ragi","quantity":"25","unit":"kg","location":"Store room"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Ragi", response.data)
        token = self.csrf('/crop-rotation')
        response = self.client.post('/crop-rotation', data={"_csrf":token,"crop":"Groundnut","previous_crop":"Maize","next_crop":"Ragi","season":"Kharif"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Groundnut", response.data)

if __name__ == '__main__': unittest.main()
