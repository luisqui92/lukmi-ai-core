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
    def test_auth(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"city-demo.json";key="a"*43
            p.write_text(json.dumps({"digest":digest(key),"expires":time.time()+10}));p.chmod(0o600)
            self.assertTrue(authorized(Path(d),key));self.assertFalse(authorized(Path(d),"b"*43))
            p.chmod(0o644);self.assertFalse(authorized(Path(d),key))
