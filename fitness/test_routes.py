import tempfile, unittest
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from fitness.business import FitnessBusiness
from fitness.routes import build_router

class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.service=FitnessBusiness(Path(tmp.name)/'gym.db')
        def device(x_device_token: str=Header(default='')):
            if x_device_token!='test-fitness': raise HTTPException(401)
        def admin(x_admin_token: str=Header(default='')):
            if x_admin_token!='test-admin': raise HTTPException(401)
        app=FastAPI(); app.include_router(build_router(self.service,device,admin))
        self.client=TestClient(app); self.addCleanup(self.client.close)
        self.base='/v1/fitness/business'; self.device={'X-Device-Token':'test-fitness'}; self.admin={'X-Admin-Token':'test-admin'}
    def test_unauthorized(self): self.assertEqual(self.client.get(self.base+'/plans').status_code,401)
    def test_cross_profile(self): self.assertEqual(self.client.get(self.base+'/plans',headers={'X-Device-Token':'test-cinema'}).status_code,401)
    def test_device_cannot_edit(self): self.assertEqual(self.client.put(self.base+'/admin/plans/month',headers=self.device,json={'name':'Test','amount_minor':15000}).status_code,401)
    def test_create_plan_and_draft(self):
        self.assertEqual(self.client.put(self.base+'/admin/plans/month',headers=self.admin,json={'name':'Test','amount_minor':15000}).status_code,200)
        self.assertEqual(len(self.client.get(self.base+'/plans',headers=self.device).json()),1)
        r=self.client.post(self.base+'/drafts',headers=self.device,json={'reference':'month'}); self.assertEqual(r.status_code,200)
        p=self.client.post(self.base+'/drafts/'+r.json()['id']+'/payment',headers=self.device).json(); self.assertIsNone(p['qr']); self.assertFalse(p['membership_active'])
    def test_invalid_amount(self): self.assertEqual(self.client.put(self.base+'/admin/plans/month',headers=self.admin,json={'name':'Test','amount_minor':1.2}).status_code,422)
    def test_invalid_plan(self): self.assertEqual(self.client.post(self.base+'/drafts',headers=self.device,json={'reference':'bad'}).status_code,400)
    def test_admin_only_coupon(self): self.assertEqual(self.client.post(self.base+'/admin/coupons',headers=self.device,json={'reference':'x'}).status_code,401)
    def test_attendance_pending(self): self.assertFalse(self.client.post(self.base+'/attendance',headers=self.device,json={'reference':'test'}).json()['access_authorized'])
if __name__=='__main__': unittest.main()
