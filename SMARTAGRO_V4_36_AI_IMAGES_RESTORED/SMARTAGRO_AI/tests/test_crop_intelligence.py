import os, sys, tempfile, unittest, re
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import app as smartagro

class UnifiedCropIntelligenceTests(unittest.TestCase):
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
    def login(self):
        r=self.client.get('/register')
        token=re.search(rb'name="_csrf" value="([^"]+)"',r.data).group(1).decode()
        self.client.post('/register',data={"_csrf":token,"name":"Crop Tester","email":"crop@test.local","password":"StrongPass123","confirm":"StrongPass123","state":"Karnataka"})
    def token(self,path):
        r=self.client.get(path)
        self.assertEqual(r.status_code,200)
        return re.search(rb'name="_csrf" value="([^"]+)"',r.data).group(1).decode()
    def test_shared_crop_engine_and_text_only_results(self):
        self.login()
        payload={"ph":"6.5","n":"80","p":"35","k":"45","rainfall":"750","temp":"27","soil":"Loam","season":"Kharif","water":"Medium"}
        token=self.token('/crop-recommendation')
        r=self.client.post('/crop-recommendation',data={"_csrf":token,**payload})
        self.assertEqual(r.status_code,200)
        self.assertIn(b"Top 8 recommended crops",r.data)
        self.assertNotIn(b"<img",r.data)
        token=self.token('/crop-comparison')
        r=self.client.post('/crop-comparison',data={"_csrf":token,**payload})
        self.assertEqual(r.status_code,200)
        self.assertIn(b"Crop comparison",r.data)
    def test_baseline_scenario_simulator(self):
        self.login()
        data={"base_ph":"6.5","base_n":"80","base_p":"35","base_k":"45","base_rainfall":"750","base_temp":"27",
              "ph":"6.0","n":"60","p":"30","k":"40","rainfall":"500","temp":"29",
              "soil":"Loam","season":"Kharif","water":"Rainfed"}
        token=self.token('/what-if-simulator')
        r=self.client.post('/what-if-simulator',data={"_csrf":token,**data})
        self.assertEqual(r.status_code,200)
        self.assertIn(b"Baseline top 8",r.data)
        self.assertIn(b"Scenario top 8",r.data)

    def test_nine_engine_transparent_fallback(self):
        self.login()
        token=self.token('/crop-recommendation')
        payload={"rainfall":"700","temp":"26","humidity":"72","soil":"Loam","season":"Kharif","water":"Medium","previous_crop":"Wheat"}
        r=self.client.post('/crop-recommendation',data={"_csrf":token,**payload})
        self.assertEqual(r.status_code,200)
        self.assertIn(b"Crop rotation",r.data)
        self.assertIn(b"Machine learning",r.data)
        self.assertIn(b"Transparent agronomic fallback",r.data)

    def test_weather_fertilizer_and_pest_pages(self):
        self.login()
        for path in ('/weather','/fertilizer','/pest-advisory'):
            self.assertEqual(self.client.get(path).status_code,200,path)

if __name__ == '__main__': unittest.main()
