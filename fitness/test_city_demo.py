import tempfile,unittest
from pathlib import Path
from fitness.city_knowledge import lookup
from fitness.city_demo import authorized,digest
import json,time
class CityTests(unittest.TestCase):
    def test_routes(self):
        self.assertIn("220",lookup("micro a circunvalacion")["title"])
        self.assertIn("G",lookup("micro G")["title"])
        self.assertIn("no llama",lookup("policia")["text"])
        self.assertIn("no calculamos",lookup("micro al aeropuerto")["text"])
    def test_emergencies(self):
        for text in ("policía","necesito ambulancia","hay un incendio","¡Me robaron!","me están robando","hubo un accidente",
                     "un ladrón","se desmayó una persona","mi amigo no respira","atropellaron a un señor","hay fuego en la tienda"):
            with self.subTest(text):
                self.assertEqual(lookup(text)["kind"],"emergency")
        for text in ("micro a circunvalación","quiero visitar el Cristo","hay un bache","dónde hay una farmacia",
                     "requisitos de licencia","museo de robots","asfalto roto en la calle"):
            with self.subTest(text):
                self.assertNotEqual(lookup(text)["kind"],"emergency")
    def test_auth(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"city-demo.json";key="a"*43
            p.write_text(json.dumps({"digest":digest(key),"expires":time.time()+10}));p.chmod(0o600)
            self.assertTrue(authorized(Path(d),key));self.assertFalse(authorized(Path(d),"b"*43))
            p.chmod(0o644);self.assertFalse(authorized(Path(d),key))
