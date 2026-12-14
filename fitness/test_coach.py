import tempfile,unittest
from datetime import datetime,timezone,timedelta
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.tenancy import TenantRegistry
from fitness.manager import build_manager_router
from fitness.members import Members,today
from fitness.coach import Coach

class CoachTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        r=TenantRegistry(tmp.name)
        a=r.provision("Demo","fitness");b=r.provision("Other","fitness")
        self.admin={"X-Admin-Token":r.issue(a,"admin")[1]}
        self.other={"X-Admin-Token":r.issue(b,"admin")[1]}
        self.device={"X-Admin-Token":r.issue(a,"device")[1]}
        p=r.authenticate(self.admin["X-Admin-Token"],"fitness","admin")
        self.s=r.fitness_service(p)
        self.s.save_plan("month","Demo",15000)
        m=Members(self.s)
        member=m.register("TEST","Socio ficticio")
        m.record_period(member["id"],"month",today()-timedelta(days=1),today()+timedelta(days=29),"test",p.credential_id)
        app=FastAPI();app.include_router(build_manager_router(r))
        self.c=TestClient(app);self.addCleanup(self.c.close)
        self.base="/v1/fitness/business/admin/coach/"
        self.body={"enabled":True,"consent_confirmed":True,"reminder_time":"07:30","weekdays":[1,2,3,4,5,6,7]}
    def config(self,headers=None,**changes):
        return self.c.put(self.base+"TEST",headers=self.admin if headers is None else headers,json=self.body|changes)
    def preview(self,headers=None):
        return self.c.get(self.base+"preview",headers=self.admin if headers is None else headers).json()
    def test_default_off(self):
        self.assertEqual(self.preview()["items"],[])
    def test_consent(self):
        self.assertEqual(self.config(consent_confirmed=False).status_code,400)
        self.assertEqual(self.preview()["items"],[])
    def test_preview(self):
        self.assertEqual(self.config().status_code,200)
        d=self.preview()
        self.assertFalse(d["delivery_enabled"])
        self.assertEqual(d["items"][0]["reference"],"TEST")
        self.assertTrue(d["items"][0]["scheduled_local"].endswith("07:30:00-04:00"))
        self.assertEqual(d["items"][0]["status"],"preview_only")
    def test_pause(self):
        self.config()
        self.assertEqual(self.config(enabled=False,consent_confirmed=False).status_code,200)
        self.assertEqual(self.preview()["items"],[])
    def test_tenant_scope(self):
        self.config()
        self.assertEqual(self.preview(self.other)["items"],[])
        self.assertEqual(self.config(headers=self.other).status_code,400)
        self.assertEqual(self.config(headers=self.device).status_code,401)
    def test_invalid_time(self):
        self.assertEqual(self.config(reminder_time="25:00").status_code,400)
    def test_expired(self):
        self.config()
        d=Coach(self.s).preview(datetime.now(timezone.utc)+timedelta(days=40))
        self.assertEqual(d["items"],[])
