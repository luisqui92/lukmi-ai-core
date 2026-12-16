import tempfile, unittest
from fitness.tenancy import TenantRegistry
from fitness.live_enrollment import LiveEnrollment

class LiveEnrollmentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r=TenantRegistry(tmp.name)
        self.t=self.r.provision("Demo","fitness")
        self.id,self.token=self.r.issue(self.t,"device")
        self.p=self.r.authenticate(self.token,"fitness","device")
        self.s=self.r.fitness_service(self.p)
        self.s.save_plan("mensual","Mensual",15000)
        self.e=LiveEnrollment(self.r,self.p)
    def count(self):
        with self.s.connection() as c:return c.execute("SELECT count(*) FROM drafts").fetchone()[0]
    def proposal(self):
        result,p=self.e.prepare({"plan_code":"mensual"})
        self.assertTrue(result["ok"])
        self.assertIn("150 bolivianos",p["message"])
        self.assertNotIn("Di sí",p["message"])
        self.assertNotIn(p["nonce"],str(result))
        return p["nonce"]
    def test_explicit_confirmation(self):
        nonce=self.proposal()
        self.assertEqual(self.count(),0)
        self.assertFalse(self.e.decide("wrong",True)["ok"])
        self.assertEqual(self.count(),0)
        result=self.e.decide(nonce,True)
        self.assertTrue(result["ok"])
        self.assertFalse(result["payment_confirmed"])
        self.assertFalse(result["membership_active"])
        self.assertEqual(self.count(),1)
        self.assertEqual(result,self.e.decide(nonce,True))
        self.assertEqual(self.count(),1)
    def test_cancel(self):
        nonce=self.proposal()
        self.assertFalse(self.e.decide(nonce,False)["ok"])
        self.assertFalse(self.e.decide(nonce,True)["ok"])
        self.assertEqual(self.count(),0)
    def test_expiry(self):
        nonce=self.proposal()
        self.e.pending=(nonce,0)
        self.assertFalse(self.e.decide(nonce,True)["ok"])
        self.assertEqual(self.count(),0)
    def test_changed_price(self):
        nonce=self.proposal()
        self.s.save_plan("mensual","Mensual",20000)
        self.assertFalse(self.e.decide(nonce,True)["ok"])
        self.assertEqual(self.count(),0)
    def test_session_scope(self):
        nonce=self.proposal()
        self.assertFalse(LiveEnrollment(self.r,self.p).decide(nonce,True)["ok"])
        self.assertEqual(self.count(),0)
    def test_revoked(self):
        nonce=self.proposal()
        self.r.revoke(self.id)
        self.assertFalse(self.e.decide(nonce,True)["ok"])
        self.assertEqual(self.count(),0)
    def test_unknown(self):
        self.assertFalse(self.e.prepare({"plan_code":"unknown"})[0]["ok"])
        self.assertEqual(self.count(),0)

    def test_pending_payment_linked_atomically(self):
        nonce=self.proposal()
        with self.s.connection() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM payment_requests").fetchone()[0],0)
        r=self.e.decide(nonce,True)
        self.assertEqual(r["payment_status"],"not_connected")
        self.assertEqual(r["amount_minor"],15000)
        self.assertIsNone(r["qr"])
        self.e.decide(nonce,True)
        with self.s.connection() as c:
            rows=c.execute("SELECT p.amount_minor,p.status,d.plan FROM payment_requests p JOIN drafts d ON p.draft=d.id").fetchall()
        self.assertEqual([tuple(row) for row in rows],[(15000,"not_connected","mensual")])
    def test_canceled_enrollment_has_no_payment(self):
        self.e.decide(self.proposal(),False)
        with self.s.connection() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM payment_requests").fetchone()[0],0)

    def test_qr_only_after_confirmation(self):
        from fitness.bank_qr import BankQR,save_qr
        from fitness.test_bank_qr import sample_png
        save_qr(self.s,BankQR(png=sample_png(),beneficiary="Demo",confirmed=True))
        result,p=self.e.prepare({"plan_code":"mensual"})
        self.assertNotIn("qr",result)
        r=self.e.decide(p["nonce"],True)
        self.assertEqual(r["qr"],sample_png())
        self.assertEqual(r["beneficiary"],"Demo")
        self.assertFalse(r["payment_confirmed"])
        self.assertFalse(r["membership_active"])
