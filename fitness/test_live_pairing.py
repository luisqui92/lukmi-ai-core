import tempfile, unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fitness.tenancy import TenantRegistry, AuthorizationError
from fitness.live_pairing import Pairings, COOKIE
from fitness.live_gateway import ORIGIN
from fitness.tenant_routes import build_tenant_router

class PairingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.r=TenantRegistry(tmp.name)
        self.t=self.r.provision("Demo","fitness")
        self.id,self.token=self.r.issue(self.t,"device")
        self.p=Pairings(self.r)
        app=FastAPI();app.include_router(build_tenant_router(self.r))
        self.c=TestClient(app);self.addCleanup(self.c.close)
        self.url="/v1/fitness/business/live/"
    def test_persistent(self):
        v=self.p.create(self.token)
        self.assertNotEqual(v,self.token)
        self.assertEqual(Pairings(self.r).resolve(v).credential_id,self.id)
        with self.r.connection() as c:
            self.assertNotEqual(c.execute("SELECT digest FROM live_pairings").fetchone()[0],v)
    def test_revocation(self):
        v=self.p.create(self.token);self.r.revoke(self.id)
        with self.assertRaises(AuthorizationError):self.p.resolve(v)
    def test_expiry(self):
        v=self.p.create(self.token)
        with self.r.connection() as c:c.execute("UPDATE live_pairings SET expires=0")
        with self.assertRaises(AuthorizationError):self.p.resolve(v)
    def test_remove_and_replace(self):
        a=self.p.create(self.token);b=self.p.create(self.token,a)
        with self.assertRaises(AuthorizationError):self.p.resolve(a)
        self.p.remove(b)
        with self.assertRaises(AuthorizationError):self.p.resolve(b)
    def test_roles(self):
        with self.assertRaises(AuthorizationError):self.p.create(self.r.issue(self.t,"admin")[1])
    def test_origin(self):
        r=self.c.post(self.url+"pair",json={"token":self.token})
        self.assertEqual(r.status_code,403)
    def test_cookie(self):
        r=self.c.post(self.url+"pair",headers={"origin":ORIGIN},json={"token":self.token})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json(),{"paired":True})
        h=r.headers["set-cookie"].lower()
        for part in ("httponly","secure","samesite=strict"):self.assertIn(part,h)
        self.assertNotIn(self.token,r.headers["set-cookie"])
        cookie=r.cookies.get(COOKIE)
        self.assertEqual(self.c.get(self.url+"status",headers={"cookie":COOKIE+"="+cookie}).json(),{"paired":True})
    def test_unpair(self):
        v=self.p.create(self.token)
        r=self.c.post(self.url+"unpair",headers={"origin":ORIGIN,"cookie":COOKIE+"="+v})
        self.assertEqual(r.status_code,200)
        with self.assertRaises(AuthorizationError):self.p.resolve(v)
    def test_anonymous(self):
        self.assertEqual(self.c.get(self.url+"status").json(),{"paired":False})

    def test_ticket_single_use(self):
        ticket=self.p.issue_ticket(self.token)
        v=self.p.redeem_ticket(ticket)
        self.assertEqual(self.p.resolve(v).credential_id,self.id)
        with self.assertRaises(AuthorizationError):self.p.redeem_ticket(ticket)
    def test_ticket_expiry(self):
        ticket=self.p.issue_ticket(self.token)
        with self.r.connection() as c:c.execute("UPDATE live_activation_tickets SET expires=0")
        with self.assertRaises(AuthorizationError):self.p.redeem_ticket(ticket)
    def test_ticket_replacement(self):
        a=self.p.issue_ticket(self.token);b=self.p.issue_ticket(self.token)
        with self.assertRaises(AuthorizationError):self.p.redeem_ticket(a)
        self.assertEqual(self.p.resolve(self.p.redeem_ticket(b)).credential_id,self.id)
    def test_ticket_http(self):
        ticket=self.p.issue_ticket(self.token)
        self.assertEqual(self.c.post(self.url+"activate",json={"token":ticket}).status_code,403)
        r=self.c.post(self.url+"activate",headers={"origin":ORIGIN},json={"token":ticket})
        self.assertEqual(r.status_code,200)
        self.assertIn("HttpOnly",r.headers["set-cookie"])
        self.assertEqual(self.c.post(self.url+"activate",headers={"origin":ORIGIN},json={"token":ticket}).status_code,401)
    def test_no_key_input(self):
        self.assertNotIn('id="token"',self.c.get(self.url).text)
