import tempfile, unittest
from uuid import uuid4
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.tenancy import TenantRegistry
from fitness.tenant_routes import build_tenant_router

class EnrollmentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        r=TenantRegistry(tmp.name)
        a=r.provision("A","fitness"); b=r.provision("B","fitness")
        self.h={"X-Device-Token":r.issue(a,"device")[1]}
        self.other={"X-Device-Token":r.issue(b,"device")[1]}
        self.second={"X-Device-Token":r.issue(a,"device")[1]}
        self.admin={"X-Device-Token":r.issue(a,"admin")[1]}
        self.svc=r.fitness_service(r.authenticate(self.h["X-Device-Token"],"fitness","device"))
        self.svc.save_plan("mensual","Mensual Demo",15000)
        app=FastAPI(); app.include_router(build_tenant_router(r))
        self.c=TestClient(app); self.addCleanup(self.c.close)
        self.url="/v1/fitness/business/conversation"
        self.session=str(uuid4())
    def turn(self,text,headers=None,session=None):
        return self.c.post(self.url,headers=self.h if headers is None else headers,json={"session_id":session or self.session,"text":text})
    def prepare(self):
        self.assertEqual(self.turn("Quiero inscribirme").json()["intent"],"enrollment_choose")
        self.assertEqual(self.turn("El plan mensual").json()["intent"],"enrollment_confirm")
    def count(self):
        with self.svc.connection() as c: return c.execute("SELECT count(*) FROM drafts").fetchone()[0]
    def test_registration(self):
        self.prepare(); r=self.turn("Sí").json()
        self.assertEqual(r["intent"],"enrollment_registered"); self.assertFalse(r["membership_active"]); self.assertFalse(r["payment_confirmed"]); self.assertEqual(r["llm_calls"],0); self.assertEqual(self.count(),1)
    def test_price(self):
        self.assertIn("150 bolivianos",self.turn("Qué planes ofrecen").json()["reply"])
    def test_no_implicit_confirmation(self):
        self.prepare(); self.assertEqual(self.count(),0)
        self.assertFalse(self.turn("tal vez").json()["handled"]); self.assertFalse(self.turn("sí").json()["handled"]); self.assertEqual(self.count(),0)
    def test_cancel(self):
        self.prepare(); self.assertEqual(self.turn("no").json()["intent"],"enrollment_cancel"); self.assertFalse(self.turn("sí").json()["handled"]); self.assertEqual(self.count(),0)
    def test_idempotency(self):
        self.prepare(); a=self.turn("sí").json(); b=self.turn("sí").json(); self.assertEqual(a["reference"],b["reference"]); self.assertEqual(self.count(),1)
    def test_price_change(self):
        self.prepare(); self.svc.save_plan("mensual","Mensual Demo",20000); self.assertEqual(self.turn("sí").json()["intent"],"enrollment_choose"); self.assertEqual(self.count(),0)
    def test_disable_plan(self):
        self.prepare(); self.svc.save_plan("mensual","Mensual Demo",15000,False); self.assertEqual(self.turn("sí").json()["intent"],"enrollment_choose"); self.assertEqual(self.count(),0)
    def test_credential_scope(self):
        self.prepare(); self.assertFalse(self.turn("sí",self.second).json()["handled"]); self.assertFalse(self.turn("sí",self.other).json()["handled"]); self.assertEqual(self.count(),0)
    def test_session_scope(self):
        self.prepare(); self.assertFalse(self.turn("sí",session=str(uuid4())).json()["handled"]); self.assertEqual(self.count(),0)
    def test_expiry(self):
        self.prepare()
        with self.svc.connection() as c: c.execute("UPDATE enrollment_dialogs SET updated=0")
        self.assertFalse(self.turn("sí").json()["handled"]); self.assertEqual(self.count(),0)
    def test_roles(self):
        self.assertEqual(self.turn("planes",{}).status_code,401); self.assertEqual(self.turn("planes",self.admin).status_code,401)
    def test_payment_pending(self):
        self.prepare(); self.turn("sí"); r=self.turn("cómo pago").json(); self.assertEqual(r["intent"],"enrollment_payment_pending"); self.assertFalse(r["payment_confirmed"])
    def test_unrelated(self):
        self.assertFalse(self.turn("qué película hay").json()["handled"])
    def test_invalid_session(self):
        self.assertEqual(self.turn("planes",session="x"*36).status_code,400)
