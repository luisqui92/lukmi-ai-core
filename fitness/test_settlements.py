import tempfile, unittest
from datetime import timedelta
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.tenancy import TenantRegistry
from fitness.manager import build_manager_router
from fitness.members import Members, today

class ManualSettlementTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        r=TenantRegistry(tmp.name)
        a=r.provision("Demo","fitness");b=r.provision("Other","fitness")
        self.admin={"X-Admin-Token":r.issue(a,"admin")[1]}
        self.device={"X-Admin-Token":r.issue(a,"device")[1]}
        self.other={"X-Admin-Token":r.issue(b,"admin")[1]}
        self.s=r.fitness_service(r.authenticate(self.admin["X-Admin-Token"],"fitness","admin"))
        self.s.save_plan("month","Demo",15000)
        self.member=Members(self.s).register("TEST","Socio ficticio")
        self.p=self.payment()
        app=FastAPI();app.include_router(build_manager_router(r))
        self.c=TestClient(app);self.addCleanup(self.c.close)
        self.base="/v1/fitness/business/admin/"
        self.body={"bank_reference":"demo-001","member_reference":"TEST","amount_minor":15000,"starts":today().isoformat(),"ends":(today()+timedelta(days=29)).isoformat(),"verified":True}
    def payment(self):
        return self.s.request_payment(self.s.create_draft("month")["id"])
    def verify(self,p=None,headers=None,**changes):
        return self.c.post(self.base+"payments/"+(p or self.p)["id"][:12]+"/verify",headers=self.admin if headers is None else headers,json=self.body|changes)
    def count(self):
        with self.s.connection() as c:return c.execute("SELECT count(*) FROM membership_periods").fetchone()[0]
    def test_confirm_and_idempotency(self):
        a=self.verify();self.assertEqual(a.status_code,200)
        self.assertEqual(a.json(),self.verify().json());self.assertEqual(self.count(),1)
        self.assertTrue(a.json()["membership_active"]);self.assertFalse(a.json()["access_authorized"])
        d=self.c.get(self.base+"overview",headers=self.admin).json()
        self.assertEqual(d["counts"]["payments"],0);self.assertEqual(d["counts"]["drafts"],0)
        self.assertEqual(d["payments"][0]["status"],"manual_verified")
    def test_requires_confirmation(self):
        self.assertEqual(self.verify(verified=False).status_code,400);self.assertEqual(self.count(),0)
    def test_wrong_amount(self):
        self.assertEqual(self.verify(amount_minor=14999).status_code,400);self.assertEqual(self.count(),0)
    def test_roles(self):
        self.assertEqual(self.verify(headers={}).status_code,401)
        self.assertEqual(self.verify(headers=self.device).status_code,401)
        self.assertEqual(self.verify(headers=self.other).status_code,400);self.assertEqual(self.count(),0)
    def test_bank_reference_duplicate(self):
        self.assertEqual(self.verify().status_code,200)
        self.assertEqual(self.verify(self.payment(),bank_reference="DEMO-001").status_code,400)
        self.assertEqual(self.count(),1)
    def test_overlap(self):
        self.assertEqual(self.verify().status_code,200)
        self.assertEqual(self.verify(self.payment(),bank_reference="different").status_code,400)
        self.assertEqual(self.count(),1)
    def test_unknown_member(self):
        self.assertEqual(self.verify(member_reference="missing").status_code,400);self.assertEqual(self.count(),0)
    def test_invalid_dates(self):
        self.assertEqual(self.verify(ends=(today()-timedelta(days=1)).isoformat()).status_code,400);self.assertEqual(self.count(),0)
