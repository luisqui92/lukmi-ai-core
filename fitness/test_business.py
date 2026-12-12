import unittest, tempfile
from pathlib import Path
from fitness.business import FitnessBusiness, BusinessError

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'gym.db'; self.b=FitnessBusiness(self.path)
    def plan(self): self.b.save_plan('month','Plan de prueba',15000)
    def benefit(self): self.b.save_benefit('wellness','Beneficio de prueba','Solo prueba')
    def test_empty(self): self.assertEqual(self.b.plans(),[]); self.assertEqual(self.b.benefits(),[])
    def test_plan(self): self.plan(); self.assertEqual(self.b.plans()[0]['amount_minor'],15000)
    def test_invalid_price(self):
        for n in (0,-1,1.2,True):
            with self.assertRaises(BusinessError): self.b.save_plan('x','test',n)
    def test_disabled(self):
        self.b.save_plan('x','test',100,False)
        with self.assertRaises(BusinessError): self.b.create_draft('x')
    def test_draft(self): self.plan(); self.assertFalse(self.b.create_draft('month')['membership_active'])
    def test_unknown_plan(self):
        with self.assertRaises(BusinessError): self.b.create_draft('unknown')
    def test_snapshot(self):
        self.plan(); d=self.b.create_draft('month'); self.b.save_plan('month','new',20000); self.assertEqual(self.b.request_payment(d['id'])['amount_minor'],15000)
    def test_payment_no_fake_qr(self):
        self.plan(); p=self.b.request_payment(self.b.create_draft('month')['id']); self.assertIsNone(p['qr']); self.assertFalse(p['membership_active'])
    def test_idempotent(self):
        self.plan(); d=self.b.create_draft('month'); self.assertEqual(self.b.request_payment(d['id']),self.b.request_payment(d['id']))
    def test_unknown_payment(self):
        with self.assertRaises(BusinessError): self.b.request_payment('bad')
    def test_benefit(self): self.benefit(); self.assertEqual(len(self.b.benefits()),1)
    def test_coupon_once(self):
        self.benefit(); code=self.b.issue_coupon('wellness')['code']; self.assertEqual(self.b.redeem_coupon(code)['status'],'redeemed')
        with self.assertRaises(BusinessError): self.b.redeem_coupon(code)
    def test_disabled_coupon(self):
        self.benefit(); code=self.b.issue_coupon('wellness')['code']; self.b.save_benefit('wellness','test','test',False)
        with self.assertRaises(BusinessError): self.b.redeem_coupon(code)
    def test_attendance_not_authorized(self): self.assertFalse(self.b.request_attendance('test')['access_authorized'])
    def test_persistence(self): self.plan(); self.assertEqual(FitnessBusiness(self.path).plans(),self.b.plans())
    def test_identifier(self):
        with self.assertRaises(BusinessError): self.b.create_draft('bad id')
if __name__=='__main__': unittest.main()
