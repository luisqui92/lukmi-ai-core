import tempfile,unittest
from datetime import timedelta
from fitness.tenancy import TenantRegistry
from fitness.members import Members,today
from fitness.business import BusinessError
from fitness.face_pilot import FacePilot
class FacePilotTests(unittest.TestCase):
    def test_supervised(self):
        with tempfile.TemporaryDirectory() as root:
            r=TenantRegistry(root);t=r.provision("Gym","fitness")
            p=r.authenticate(r.issue(t,"admin")[1],"fitness","admin")
            s=r.fitness_service(p);s.save_plan("monthly","Mensual",15000)
            m=Members(s);a=m.register("DEMO001","Demo")
            f=FacePilot(s);code=f.ticket("DEMO001")["code"]
            with self.assertRaises(BusinessError):f.redeem("DEMO001",code,False)
            self.assertTrue(f.redeem("DEMO001",code,True)["ok"])
            with self.assertRaises(BusinessError):f.redeem("DEMO001",code,True)
            with self.assertRaises(BusinessError):f.request("DEMO001","face_local_unverified")
            m.record_period(a["id"],"monthly",today(),today()+timedelta(days=30),"DEMO-PAY","demo")
            q=f.request("DEMO001","face_local_unverified")
            self.assertEqual(q["status"],"pending_review")
            self.assertEqual(f.request("DEMO001","manual")["id"],q["id"])
            with self.assertRaises(BusinessError):f.confirm(q["id"],p.credential_id,False)
            out=f.confirm(q["id"],p.credential_id,True)
            self.assertEqual(out["status"],"verified")
            self.assertFalse(out["access_authorized"])

    def test_automatic_grant_and_revocation(self):
        with tempfile.TemporaryDirectory() as root:
            r=TenantRegistry(root);t=r.provision("Gym","fitness")
            p=r.authenticate(r.issue(t,"admin")[1],"fitness","admin")
            s=r.fitness_service(p);s.save_plan("monthly","Mensual",15000)
            m=Members(s);a=m.register("DEMO001","Luis Demo")
            m.record_period(a["id"],"monthly",today(),today()+timedelta(days=30),"DEMO-PAY","demo")
            f=FacePilot(s)
            code=f.ticket("DEMO001")["code"]
            grant=f.redeem("DEMO001",code,True,"device-1",True)["grant"]
            with self.assertRaises(BusinessError):f.auto_entry(grant,"device-2")
            out=f.auto_entry(grant,"device-1")
            self.assertEqual(out["status"],"pilot_auto")
            self.assertEqual(out["first_name"],"Luis")
            self.assertFalse(out["access_authorized"])
            self.assertEqual(f.auto_entry(grant,"device-1")["status"],"already_recorded")
            f.revoke("DEMO001")
            with self.assertRaises(BusinessError):f.auto_entry(grant,"device-1")
