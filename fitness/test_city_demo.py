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


    def test_expanded_knowledge(self):
        from fitness.city_knowledge import CATALOG
        self.assertEqual(len(CATALOG),28)
        cases={
            "¿Cómo pago los impuestos de mi vehículo?":"Impuesto vehicular",
            "¿Dónde queda la subalcaldía Tunari?":"Subalcaldía Tunari",
            "Quiero pagar por QR":"Pagos municipales",
            "Necesito permiso de viaje para mi hijo":"Autorización de viaje nacional",
            "¿Dónde hay wifi gratis?":"Internet público",
            "¿Puedo visitar Palacio Portales?":"Palacio Portales",
            "Quiero reportar un bache":"Reclamo ciudadano",
        }
        for question,title in cases.items():
            with self.subTest(question=question):
                result=lookup(question)
                self.assertEqual(result["title"],title)
                self.assertTrue(result["url"].startswith("https://"))
        self.assertEqual(lookup("necesito policía en la plaza")["kind"],"emergency")
        self.assertIn("no calculamos",lookup("micro al Cristo")["text"])


    def test_operator_confirmation(self):
        from unittest.mock import patch
        from fitness.city_call_bridge import Confirmation
        gate=Confirmation()
        with patch("fitness.city_call_bridge.request_call",return_value={"status":"requested"}) as call:
            root=Path("/tmp")
            self.assertEqual(gate.confirm(root)["status"],"not_confirmed")
            gate.offer()
            self.assertEqual(gate.confirm(root)["status"],"not_confirmed")
            gate.turn_finished()
            gate.cancel()
            self.assertEqual(gate.confirm(root)["status"],"not_confirmed")
            gate.offer()
            gate.turn_finished()
            self.assertEqual(gate.confirm(root)["status"],"requested")
            self.assertEqual(gate.confirm(root)["status"],"not_confirmed")
            call.assert_called_once_with(root)


    def test_tax_rehearsal(self):
        from fitness.city_tax_demo import TaxDemo
        demo=TaxDemo()
        self.assertEqual(demo.run("qr")["status"],"not_started")
        self.assertEqual(demo.run("begin")["total_bs"],1000)
        self.assertEqual(demo.run("qr")["status"],"select_first")
        self.assertEqual(demo.run("2025")["total_bs"],480)
        self.assertEqual(demo.run("2026")["total_bs"],520)
        self.assertEqual(demo.run("both")["total_bs"],1000)
        result=demo.run("qr")
        self.assertEqual(result["status"],"simulated_proforma")
        self.assertIn("ficticios",result["notice"])
        demo.run("cancel")
        self.assertEqual(demo.run("qr")["status"],"not_started")
        self.assertIn("código de verificación",lookup("quiero pagar los impuestos de mi carro")["text"])


    def test_route_planner(self):
        from fitness.city_services_demo import route
        r=route("Paseo Aranjuez","Circunvalación")
        self.assertEqual(r["status"],"direct")
        self.assertIn("220 rosado",[x["linea"] for x in r["opciones"]])
        self.assertEqual(route("América y Potosí","Plaza Colón")["status"],"direct")
        self.assertEqual(route("Paseo Aranjuez","aeropuerto")["status"],"unknown")
        self.assertEqual(route("","Plaza Colón")["status"],"missing")
    def test_demo_incident(self):
        import sqlite3
        from fitness.city_services_demo import Reports
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            r=Reports(root)
            self.assertEqual(r.run("confirm")["status"],"not_confirmed")
            self.assertEqual(r.run("prepare","bache","América y Pando")["status"],"confirm")
            self.assertEqual(r.run("cancel")["status"],"cancelled")
            self.assertEqual(r.run("confirm")["status"],"not_confirmed")
            r.run("prepare","bache","América y Pando")
            result=r.run("confirm")
            self.assertEqual(result["status"],"registered_demo")
            self.assertTrue(result["codigo"].startswith("DEMO-"))
            self.assertEqual(r.run("status"),result)
            self.assertEqual(r.run("confirm")["status"],"not_confirmed")
            with sqlite3.connect(root/"city-reports-demo.sqlite") as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM reports").fetchone()[0],1)
