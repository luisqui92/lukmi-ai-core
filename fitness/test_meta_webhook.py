import unittest,json,hmac,hashlib,time,tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.meta_webhook import build_meta_router,messages,valid_signature
from fitness.tenancy import TenantRegistry
class MetaWebhookTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);self.r=TenantRegistry(root/"commercial")
        a=self.r.provision("Gym","fitness");self.dev=self.r.issue(a,"device")[1]
        self.cfg={"app_secret":"a"*32,"verify_token":"b"*43,"phone_id":"123456789","version":"v27.0","device_token":self.dev}
        for name,data in (("meta-webhook.json",json.dumps(self.cfg)),("meta.key","fake-test-token")):
            p=root/name;p.write_text(data);p.chmod(0o600)
        app=FastAPI();app.include_router(build_meta_router(self.r));self.c=TestClient(app);self.addCleanup(self.c.close)
        self.url="/coach/webhook"
    def body(self,text="GYM AYUDA",phone="123456789"):
        return {"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":{"metadata":{"phone_number_id":phone},"messages":[{"from":"59170000000","id":"event1","timestamp":str(int(time.time())),"type":"text","text":{"body":text}}]}}]}]}
    def post(self,payload,signature=True):
        raw=json.dumps(payload).encode()
        sig="sha256="+hmac.new(self.cfg["app_secret"].encode(),raw,hashlib.sha256).hexdigest()
        return self.c.post(self.url,content=raw,headers={"x-hub-signature-256":sig if signature else "wrong"})
    def test_challenge(self):
        self.assertEqual(self.c.get(self.url,params={"hub.mode":"subscribe","hub.verify_token":self.cfg["verify_token"],"hub.challenge":"123"}).text,"123")
        self.assertEqual(self.c.get(self.url).status_code,403)
    def test_signature(self):
        self.assertEqual(self.post(self.body(),False).status_code,403)
    def test_reply_and_duplicate(self):
        with patch("fitness.meta_webhook.send_text") as send:
            self.assertEqual(self.post(self.body()).status_code,200)
            self.assertEqual(self.post(self.body()).status_code,200)
            send.assert_called_once()
            self.assertEqual(send.call_args.args[2],"59170000000")
    def test_wrong_number_or_scope(self):
        with patch("fitness.meta_webhook.send_text") as send:
            self.assertEqual(self.post(self.body("Cita médica")).status_code,200)
            self.assertEqual(self.post(self.body(phone="99999999")).status_code,200)
            send.assert_not_called()
