import tempfile,time,unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.tenancy import TenantRegistry
from fitness.manager import build_manager_router
from fitness.members import Members
from fitness.whatsapp_coach import build_whatsapp_coach_router
class WhatsAppCoachTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        r=TenantRegistry(tmp.name);a=r.provision("Gym","fitness");b=r.provision("Other","fitness")
        self.admin={"X-Admin-Token":r.issue(a,"admin")[1]}
        self.device={"X-Device-Token":r.issue(a,"device")[1]}
        self.other={"X-Device-Token":r.issue(b,"device")[1]}
        self.s=r.fitness_service(r.authenticate(self.admin["X-Admin-Token"],"fitness","admin"))
        Members(self.s).register("TEST","Socio ficticio")
        app=FastAPI();app.include_router(build_manager_router(r))
        self.c=TestClient(app);self.addCleanup(self.c.close);self.base="/v1/fitness/business/"
        self.n=0
    def invite(self):return self.c.post(self.base+"admin/coach/TEST/invite",headers=self.admin).json()["message"]
    def send(self,text,headers=None,**kw):
        self.n+=1
        return self.c.post(self.base+"coach/relay",headers=self.device if headers is None else headers,json={"text":text,"sender":"59170000000","timestamp":int(time.time()),"message_id":str(self.n)}|kw)
    def link(self):self.assertIn("vinculado",self.send(self.invite()).json()["reply"])
    def test_clinic_never_routed(self):
        self.link()
        self.assertFalse(self.send("Quiero una cita clínica").json()["handled"])
    def test_link_and_goal(self):
        self.link()
        self.assertIn("fuerza",self.send("GYM OBJETIVO FUERZA").json()["reply"])
        self.assertIn("técnica",self.send("GYM RUTINA").json()["reply"])
    def test_code_single_use(self):
        code=self.invite();self.send(code)
        self.assertIn("inválido",self.send(code,sender="59170000001").json()["reply"])
    def test_tenant(self):
        code=self.invite()
        self.assertIn("inválido",self.send(code,headers=self.other).json()["reply"])
        self.assertIn("vinculado",self.send(code).json()["reply"])
    def test_no_auth(self):
        self.assertEqual(self.send("GYM AYUDA",headers={}).status_code,401)
    def test_duplicate(self):
        self.link();self.send("GYM ENTRENE",message_id="event")
        self.assertEqual(self.send("GYM ENTRENE",message_id="event").json()["status"],"duplicate")
    def test_unlink(self):
        self.link();self.send("GYM BAJA")
        self.assertIn("código",self.send("GYM MEMBRESIA").json()["reply"])
    def test_expired(self):
        self.assertEqual(self.send("GYM AYUDA",timestamp=1).json()["status"],"expired")
