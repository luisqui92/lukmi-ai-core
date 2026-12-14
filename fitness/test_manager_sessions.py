import tempfile
import unittest
from unittest.mock import patch
from fitness.tenancy import TenantRegistry, AuthorizationError
from fitness.manager_sessions import ManagerSessions, ACCESS_LIFETIME, LIFETIME

class ManagerSessionTests(unittest.TestCase):
    def test_persist_logout_and_revoke(self):
        with tempfile.TemporaryDirectory() as root:
            r=TenantRegistry(root)
            tenant=r.provision("Prueba","fitness")
            cid,key=r.issue(tenant,"admin")
            s=ManagerSessions(r)
            cookie=s.start(key)
            access=s.access(cookie)
            self.assertEqual(r.authenticate(access,"fitness","admin").tenant_id,tenant)
            with self.assertRaises(AuthorizationError):r.authenticate(access,"fitness","device")
            with self.assertRaises(AuthorizationError):r.authenticate(cookie,"fitness","admin")
            with self.assertRaises(AuthorizationError):s.start(access)
            restored=ManagerSessions(TenantRegistry(root))
            other=restored.access(cookie)
            self.assertEqual(r.authenticate(other,"fitness","admin").credential_id,cid)
            restored.close(cookie)
            for a in (access,other):
                with self.assertRaises(AuthorizationError):r.authenticate(a,"fitness","admin")
            cookie=s.start(key)
            access=s.access(cookie)
            r.revoke(cid)
            with self.assertRaises(AuthorizationError):s.access(cookie)
            with self.assertRaises(AuthorizationError):r.authenticate(access,"fitness","admin")
    def test_expiry(self):
        with tempfile.TemporaryDirectory() as root:
            r=TenantRegistry(root)
            t=r.provision("Prueba","fitness")
            _,key=r.issue(t,"admin")
            s=ManagerSessions(r)
            with patch("time.time",return_value=10000):
                cookie=s.start(key)
                access=s.access(cookie)
            with patch("time.time",return_value=10000+ACCESS_LIFETIME):
                with self.assertRaises(AuthorizationError):r.authenticate(access,"fitness","admin")
                self.assertTrue(s.access(cookie))
            with patch("time.time",return_value=10000+LIFETIME):
                with self.assertRaises(AuthorizationError):s.access(cookie)
    def test_device_cannot_start_admin_session(self):
        with tempfile.TemporaryDirectory() as root:
            r=TenantRegistry(root)
            t=r.provision("Prueba","fitness")
            _,key=r.issue(t,"device")
            with self.assertRaises(AuthorizationError):ManagerSessions(r).start(key)
