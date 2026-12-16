import tempfile, unittest
from fitness.tenancy import TenantRegistry
from fitness.live_tools import build_setup, execute_tool

class LiveToolsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r=TenantRegistry(tmp.name)
        a=self.r.provision("A","fitness")
        b=self.r.provision("B","fitness")
        self.a=self.r.authenticate(self.r.issue(a,"device")[1],"fitness","device")
        self.b=self.r.authenticate(self.r.issue(b,"device")[1],"fitness","device")
        self.admin=self.r.authenticate(self.r.issue(a,"admin")[1],"fitness","admin")
        self.s=self.r.fitness_service(self.a)
        self.s.save_plan("month","Demo A",15000)
        self.s.save_plan("hidden","Oculto",10000,False)
        self.s.save_benefit("wellness","Demo","Condiciones")
    def call(self,name,args=None,p=None):
        return execute_tool(self.r,p or self.a,name,{} if args is None else args)
    def test_setup(self):
        s=build_setup("gemini-3.1-flash-live-preview","fitness")["setup"]
        self.assertEqual(s["generationConfig"]["responseModalities"],["AUDIO"])
        self.assertEqual(len(s["tools"][0]["functionDeclarations"]),4)
    def test_other_profiles(self):
        for p in ("cinema","banking"):
            self.assertNotIn("tools",build_setup("gemini-3.1-flash-live-preview",p)["setup"])
    def test_bad_setup(self):
        with self.assertRaises(ValueError): build_setup("bad","fitness")
        with self.assertRaises(ValueError): build_setup("gemini-test","unknown")
    def test_catalog(self):
        self.assertEqual(self.call("consultar_planes")["plans"],[{"code":"month","name":"Demo A","amount_minor":15000}])
    def test_benefits(self):
        self.assertEqual(self.call("consultar_beneficios")["benefits"],[{"title":"Demo","terms":"Condiciones"}])
    def test_isolation(self):
        self.assertEqual(self.call("consultar_planes",p=self.b)["plans"],[])
    def test_no_admin_or_mutations(self):
        self.assertFalse(self.call("consultar_planes",p=self.admin)["ok"])
        self.assertFalse(self.call("crear_inscripcion")["ok"])
        self.assertFalse(self.call("consultar_planes",{"tenant":"other"})["ok"])
    def test_revoked(self):
        self.r.revoke(self.a.credential_id)
        self.assertFalse(self.call("consultar_planes")["ok"])
    def test_bounded_catalog(self):
        for i in range(10): self.s.save_plan("p"+str(i),"Plan "+str(i),10000)
        r=self.call("consultar_planes")
        self.assertEqual(len(r["plans"]),8)
        self.assertTrue(r["more"])

    def test_reception_facts(self):
        from fitness.reception_info import ReceptionInfo,save_info
        self.assertEqual(self.call("consultar_recepcion")["info"]["hours"],"")
        save_info(self.s,ReceptionInfo(name="Demo A",hours="Lunes 08:00 a 17:00"))
        self.assertEqual(self.call("consultar_recepcion")["info"]["hours"],"Lunes 08:00 a 17:00")
        self.assertEqual(self.call("consultar_recepcion",p=self.b)["info"]["hours"],"")
        self.assertFalse(self.call("consultar_recepcion",p=self.admin)["ok"])
        self.assertFalse(self.call("consultar_recepcion",{"hours":"falso"})["ok"])
