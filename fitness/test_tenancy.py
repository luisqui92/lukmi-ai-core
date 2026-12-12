import tempfile
import unittest
from fitness.tenancy import TenantRegistry, AuthorizationError, Principal

class TenantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.registry = TenantRegistry(self.tmp.name)
        self.a = self.registry.provision("Gym A", "fitness")
        self.b = self.registry.provision("Gym B", "fitness")
        self.c = self.registry.provision("Cinema C", "cinema")
        self.a_id, self.a_token = self.registry.issue(self.a,"device")
        self.b_id, self.b_token = self.registry.issue(self.b,"device")
        self.admin_id,self.admin_token = self.registry.issue(self.a,"admin")
        self.c_id,self.c_token = self.registry.issue(self.c,"device")

    def principal(self, token, role="device"):
        return self.registry.authenticate(token,"fitness",role)

    def test_device_scope(self):
        self.assertEqual(self.principal(self.a_token).tenant_id,self.a)

    def test_admin_scope(self):
        self.assertEqual(self.principal(self.admin_token,"admin").role,"admin")

    def test_wrong_role(self):
        with self.assertRaises(AuthorizationError):
            self.principal(self.a_token,"admin")

    def test_wrong_profile(self):
        with self.assertRaises(AuthorizationError):
            self.principal(self.c_token)

    def test_invalid_token(self):
        for token in ("", "x"*43, "ñ"*43, None):
            with self.assertRaises(AuthorizationError):
                self.principal(token)

    def test_revocation(self):
        self.assertTrue(self.registry.revoke(self.a_id))
        with self.assertRaises(AuthorizationError):
            self.principal(self.a_token)
        self.assertEqual(self.principal(self.b_token).tenant_id,self.b)

    def test_disabled_tenant(self):
        self.registry.disable(self.a)
        for token,role in ((self.a_token,"device"),(self.admin_token,"admin")):
            with self.assertRaises(AuthorizationError):
                self.principal(token,role)

    def test_no_issue_disabled(self):
        self.registry.disable(self.a)
        with self.assertRaises(AuthorizationError):
            self.registry.issue(self.a,"device")

    def test_hash_storage(self):
        with self.registry.connection() as c:
            row=c.execute("SELECT digest FROM credentials WHERE id=?",(self.a_id,)).fetchone()
        self.assertNotEqual(row["digest"],self.a_token)
        self.assertEqual(len(row["digest"]),64)

    def test_plan_isolation(self):
        a=self.registry.fitness_service(self.principal(self.a_token))
        b=self.registry.fitness_service(self.principal(self.b_token))
        a.save_plan("month","Plan A",10000)
        b.save_plan("month","Plan B",20000)
        self.assertEqual(a.plans()[0]["name"],"Plan A")
        self.assertEqual(b.plans()[0]["name"],"Plan B")

    def test_draft_isolation(self):
        a=self.registry.fitness_service(self.principal(self.a_token))
        b=self.registry.fitness_service(self.principal(self.b_token))
        a.save_plan("month","A",10000)
        draft=a.create_draft("month")
        from fitness.business import BusinessError
        with self.assertRaises(BusinessError):
            b.request_payment(draft["id"])

    def test_coupon_isolation(self):
        a=self.registry.fitness_service(self.principal(self.a_token))
        b=self.registry.fitness_service(self.principal(self.b_token))
        a.save_benefit("wellness","Demo","Demo")
        coupon=a.issue_coupon("wellness")
        from fitness.business import BusinessError
        with self.assertRaises(BusinessError):
            b.redeem_coupon(coupon["code"])

    def test_forged_principal(self):
        p=Principal(self.b,"fitness","device",self.a_id)
        with self.assertRaises(AuthorizationError):
            self.registry.fitness_service(p)

    def test_revoked_principal(self):
        p=self.principal(self.a_token)
        self.registry.revoke(self.a_id)
        with self.assertRaises(AuthorizationError):
            self.registry.fitness_service(p)
