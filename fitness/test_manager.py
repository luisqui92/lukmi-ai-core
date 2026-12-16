import tempfile, unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.tenancy import TenantRegistry
from fitness.manager import build_manager_router

class ManagerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        r=TenantRegistry(tmp.name)
        a=r.provision("A","fitness")
        b=r.provision("B","fitness")
        self.at=r.issue(a,"admin")[1]
        self.bt=r.issue(b,"admin")[1]
        self.dt=r.issue(a,"device")[1]
        self.r=r
        svc=r.fitness_service(r.authenticate(self.at,"fitness","admin"))
        svc.save_plan("one","Private A",10000)
        svc.save_plan("off","Inactive A",5000,False)
        d=svc.create_draft("one")
        svc.request_payment(d["id"])
        svc.request_attendance("TEST")
        self.draft_id=d["id"]
        app=FastAPI()
        app.include_router(build_manager_router(r))
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        self.base="/v1/fitness/business/"
    def overview(self, token):
        return self.client.get(self.base+"admin/overview",headers={"X-Admin-Token":token})
    def test_shell(self):
        resp=self.client.get(self.base+"manager/")
        self.assertEqual(resp.status_code,200)
        self.assertIn("Fitness Manager",resp.text)
        self.assertNotIn("__NONCE__",resp.text)
        self.assertNotIn(self.at,resp.text)
        self.assertIn("frame-ancestors 'none'",resp.headers["content-security-policy"])
    def test_unauthorized(self):
        self.assertEqual(self.overview("").status_code,401)
    def test_device_rejected(self):
        self.assertEqual(self.overview(self.dt).status_code,401)
    def test_overview(self):
        resp=self.overview(self.at)
        self.assertEqual(resp.status_code,200)
        self.assertEqual(resp.headers["cache-control"],"no-store")
        d=resp.json()
        self.assertEqual(len(d["plans"]),2)
        self.assertEqual(d["counts"]["plans"],1)
        self.assertEqual(d["counts"]["drafts"],1)
        self.assertEqual(d["counts"]["payments"],1)
        self.assertEqual(d["counts"]["attendance"],1)
        self.assertNotIn(self.draft_id,resp.text)
    def test_isolation(self):
        d=self.overview(self.bt).json()
        self.assertEqual(d["plans"],[])
        self.assertEqual(d["drafts"],[])
        self.assertEqual(d["attendance"],[])
    def test_revocation(self):
        p=self.r.authenticate(self.at,"fitness","admin")
        self.r.revoke(p.credential_id)
        self.assertEqual(self.overview(self.at).status_code,401)

    def test_qr_admin_only_and_tenant_scope(self):
        from fitness.test_bank_qr import sample_png
        body={"png":sample_png(),"beneficiary":"Demo A","confirmed":True}
        url=self.base+"admin/bank-qr"
        self.assertEqual(self.client.put(url,json=body,headers={"X-Admin-Token":self.dt}).status_code,401)
        self.assertEqual(self.client.put(url,json=body,headers={"X-Admin-Token":self.at}).status_code,200)
        self.assertEqual(self.overview(self.at).json()["bank_qr"],{"configured":True,"beneficiary":"Demo A"})
        self.assertFalse(self.overview(self.bt).json()["bank_qr"]["configured"])
        self.assertEqual(self.client.put(url,json={"png":""},headers={"X-Admin-Token":self.at}).status_code,200)
        self.assertFalse(self.overview(self.at).json()["bank_qr"]["configured"])
