import tempfile, unittest
from datetime import timedelta
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.tenancy import TenantRegistry
from fitness.manager import build_manager_router
from fitness.members import today

class MemberTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        reg=TenantRegistry(tmp.name)
        a=reg.provision("A","fitness"); b=reg.provision("B","fitness")
        self.admin={"X-Admin-Token":reg.issue(a,"admin")[1]}
        self.other={"X-Admin-Token":reg.issue(b,"admin")[1]}
        self.device={"X-Admin-Token":reg.issue(a,"device")[1]}
        for h in (self.admin,self.other):
            s=reg.fitness_service(reg.authenticate(h["X-Admin-Token"],"fitness","admin"))
            s.save_plan("monthly","Demo",10000)
        app=FastAPI(); app.include_router(build_manager_router(reg))
        self.c=TestClient(app); self.addCleanup(self.c.close)
        self.url="/v1/fitness/business/admin/members"
        self.member=self.c.post(self.url,headers=self.admin,json={"name":"Socio ficticio","reference":"demo"}).json()["id"]
        self.path=self.url+"/"+self.member+"/periods"
        self.body={"plan_id":"monthly","starts":today().isoformat(),"ends":(today()+timedelta(days=29)).isoformat(),"external_reference":"verify-demo","manually_verified":True}
    def add(self, **changes):
        return self.c.post(self.path,headers=self.admin,json=self.body|changes)
    def status(self):
        return self.c.get(self.url,headers=self.admin).json()["items"][0]["membership_status"]
    def test_registration(self):
        self.assertEqual(self.status(),"unverified")
    def test_duplicate(self):
        self.assertEqual(self.c.post(self.url,headers=self.admin,json={"name":"Otra","reference":"demo"}).status_code,400)
    def test_roles(self):
        self.assertEqual(self.c.get(self.url).status_code,401)
        self.assertEqual(self.c.get(self.url,headers=self.device).status_code,401)
    def test_tenants(self):
        self.assertEqual(self.c.get(self.url,headers=self.other).json()["items"],[])
        self.assertEqual(self.c.get(self.path,headers=self.other).status_code,400)
        self.assertEqual(self.c.post(self.path,headers=self.other,json=self.body).status_code,400)
    def test_verified_only(self):
        self.assertEqual(self.add(manually_verified=False).status_code,400)
        self.assertEqual(self.status(),"unverified")
    def test_valid(self):
        r=self.add()
        self.assertEqual(r.status_code,200)
        self.assertFalse(r.json()["payment_confirmed"])
        self.assertFalse(r.json()["access_authorized"])
        self.assertEqual(self.status(),"valid")
    def test_idempotent(self):
        self.assertEqual(self.add().json(),self.add().json())
    def test_overlap(self):
        self.assertEqual(self.add().status_code,200)
        self.assertEqual(self.add(external_reference="other").status_code,400)
    def test_reused_reference(self):
        self.assertEqual(self.add().status_code,200)
        self.assertEqual(self.add(ends=(today()+timedelta(days=30)).isoformat()).status_code,400)
    def test_expired(self):
        self.assertEqual(self.add(starts=(today()-timedelta(days=30)).isoformat(),ends=(today()-timedelta(days=1)).isoformat()).status_code,200)
        self.assertEqual(self.status(),"expired")
    def test_future(self):
        self.assertEqual(self.add(starts=(today()+timedelta(days=1)).isoformat()).status_code,200)
        self.assertEqual(self.status(),"scheduled")
    def test_renewal(self):
        self.assertEqual(self.add().status_code,200)
        self.assertEqual(self.add(starts=(today()+timedelta(days=30)).isoformat(),ends=(today()+timedelta(days=59)).isoformat(),external_reference="renewal").status_code,200)
        self.assertEqual(len(self.c.get(self.path,headers=self.admin).json()),2)
    def test_invalid_dates(self):
        self.assertEqual(self.add(ends=(today()-timedelta(days=1)).isoformat()).status_code,400)
    def test_search(self):
        self.assertEqual(len(self.c.get(self.url+"?q=ficticio",headers=self.admin).json()["items"]),1)
        self.assertEqual(self.c.get(self.url+"?q=missing",headers=self.admin).json()["items"],[])
