import tempfile, unittest
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from fitness.tenancy import TenantRegistry
from fitness.live_gateway import Budget, valid_audio, config, ORIGIN
from fitness.tenant_routes import build_tenant_router

class LiveGatewayTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.r=TenantRegistry(self.root/"commercial")
        self.t=self.r.provision("Demo","fitness")
        app=FastAPI();app.include_router(build_tenant_router(self.r))
        self.c=TestClient(app);self.addCleanup(self.c.close)
        self.url="/v1/fitness/business/live/"
    def test_page(self):
        p=self.c.get(self.url)
        self.assertEqual(p.status_code,200)
        self.assertIn("LUKMI FITNESS",p.text)
        self.assertIn("audienceCount",p.text)
        self.assertIn("bankQRImage",p.text)
        self.assertEqual(p.headers["cache-control"],"no-store")
        self.assertIn("frame-ancestors 'none'",p.headers["content-security-policy"])
    def test_assets(self):
        for name in ("audio.js","worklet.js"):
            self.assertEqual(self.c.get(self.url+name).status_code,200)
    def test_budget(self):
        b=Budget()
        for i in range(10):
            self.assertTrue(b.acquire(i))
            self.assertFalse(b.acquire(i))
            b.release()
        self.assertFalse(b.acquire(100))
        self.assertTrue(b.acquire(3600))
    def test_frames(self):
        for b in (b"",b"x",b"x"*12802,"test",None):self.assertFalse(valid_audio(b))
        self.assertTrue(valid_audio(b"x"*3200))
    def test_secret_permissions(self):
        p=self.root/"live.key";p.write_text("fake-test-key");p.chmod(0o644)
        with self.assertRaises(ValueError):config(self.r)
        p.chmod(0o600)
        url,setup=config(self.r)
        self.assertIn("key=fake-test-key",url)
        self.assertIn("setup",setup)
    def test_origin(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.c.websocket_connect(self.url+"ws",headers={"origin":"https://example.org"}):pass
    def test_invalid_token(self):
        with self.c.websocket_connect(self.url+"ws",headers={"origin":ORIGIN}) as w:
            w.send_json({"token":"invalid"})
            with self.assertRaises(WebSocketDisconnect) as e:w.receive_json()
            self.assertEqual(e.exception.code,1008)
    def test_admin_rejected(self):
        with self.c.websocket_connect(self.url+"ws",headers={"origin":ORIGIN}) as w:
            w.send_json({"token":self.r.issue(self.t,"admin")[1]})
            with self.assertRaises(WebSocketDisconnect) as e:w.receive_json()
            self.assertEqual(e.exception.code,1008)

    def test_fitness_group_greeting(self):
        from fitness.live_gateway import fitness_greeting
        self.assertIn("ustedes",fitness_greeting(True))
        self.assertIn("singular",fitness_greeting(False))
        self.assertIn("No afirmes reconocer",fitness_greeting(True))
    def test_anonymous_group_tracking(self):
        import shutil,subprocess
        node=shutil.which("node")
        if not node:self.skipTest("Node no disponible")
        js=Path(__file__).with_name("live_audio.js").read_text()
        tracker=js[js.index("class FitnessAudience"):js.index("const fitnessAudience=")]
        program=tracker+"""
const assert=require('node:assert/strict');
const a=new FitnessAudience();
const boxes=[30,130,230,330,430].map(originX=>({originX,originY:100,width:64,height:85}));
for(let t=0;t<=1000;t+=250)a.update(t,boxes,640,480);
assert.equal(a.count,5);
a.update(1250,boxes.slice(0,3),640,480);assert.equal(a.count,5);
for(let t=1500;t<=4000;t+=250)a.update(t,boxes.slice(0,3),640,480);
assert.equal(a.count,3);
for(let t=4250;t<=7500;t+=250)a.update(t,[],640,480);
assert.equal(a.count,0);assert.equal(a.tracks.length,0);
a.reset();assert.equal(a.count,0);
"""
        subprocess.run([node,"-e",program],check=True,capture_output=True,text=True,timeout=10)
