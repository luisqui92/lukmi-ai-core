import tempfile
import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.tenancy import TenantRegistry
from fitness.tenant_routes import build_tenant_router

class TenantApiTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r=TenantRegistry(tmp.name)
        a=self.r.provision("Test A","fitness")
        b=self.r.provision("Test B","fitness")
        c=self.r.provision("Test C","cinema")
        self.ad={"X-Admin-Token":self.r.issue(a,"admin")[1]}
        self.bd={"X-Admin-Token":self.r.issue(b,"admin")[1]}
        self.ak,self.at=self.r.issue(a,"device")
        self.ah={"X-Device-Token":self.at}
        self.bh={"X-Device-Token":self.r.issue(b,"device")[1]}
        self.ch={"X-Device-Token":self.r.issue(c,"device")[1]}
        app=FastAPI()
        app.include_router(build_tenant_router(self.r))
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        self.base="/v1/fitness/business"

    def plan(self, headers, name, amount):
        return self.client.put(self.base+"/admin/plans/month",headers=headers,json={"name":name,"amount_minor":amount})

    def test_http_plan_isolation(self):
        self.assertEqual(self.plan(self.ad,"A",10000).status_code,200)
        self.assertEqual(self.plan(self.bd,"B",20000).status_code,200)
        self.assertEqual(self.client.get(self.base+"/plans",headers=self.ah).json()[0]["name"],"A")
        self.assertEqual(self.client.get(self.base+"/plans",headers=self.bh).json()[0]["name"],"B")

    def test_http_draft_isolation(self):
        self.plan(self.ad,"A",10000)
        d=self.client.post(self.base+"/drafts",headers=self.ah,json={"reference":"month"}).json()
        path=self.base+"/drafts/"+d["id"]+"/payment"
        self.assertEqual(self.client.post(path,headers=self.bh).status_code,400)
        self.assertFalse(self.client.post(path,headers=self.ah).json()["membership_active"])

    def test_http_roles(self):
        self.assertEqual(self.plan({"X-Admin-Token":self.at},"A",10000).status_code,401)
        self.assertEqual(self.client.get(self.base+"/plans",headers={"X-Device-Token":self.ad["X-Admin-Token"]}).status_code,401)

    def test_http_profile(self):
        self.assertEqual(self.client.get(self.base+"/plans",headers=self.ch).status_code,401)

    def test_http_revocation(self):
        self.r.revoke(self.ak)
        self.assertEqual(self.client.get(self.base+"/plans",headers=self.ah).status_code,401)
        self.assertEqual(self.client.get(self.base+"/plans",headers=self.bh).status_code,200)

    def test_http_no_token(self):
        self.assertEqual(self.client.get(self.base+"/plans").status_code,401)
