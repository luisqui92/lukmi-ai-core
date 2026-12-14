"""Tenant registry and scoped credentials for the commercial pilot.

Provisioning is an operator-only offline operation; no public provisioning API.
Each Fitness tenant has a separate SQLite file. No migration of existing data.
"""
import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from fitness.business import FitnessBusiness

PROFILES = frozenset(("fitness", "cinema", "banking"))
ROLES = frozenset(("device", "admin"))

class AuthorizationError(Exception):
    pass

@dataclass(frozen=True)
class Principal:
    tenant_id: str
    profile: str
    role: str
    credential_id: str

class TenantRegistry:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = self.root / "registry.sqlite3"
        with self.connection() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS tenants(
                id TEXT PRIMARY KEY, name TEXT NOT NULL,
                profile TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS credentials(
                id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
                role TEXT NOT NULL, digest TEXT NOT NULL UNIQUE,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS manager_sessions(
                digest TEXT PRIMARY KEY, credential_id TEXT NOT NULL REFERENCES credentials(id),
                expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS manager_access(
                digest TEXT PRIMARY KEY, session_digest TEXT NOT NULL REFERENCES manager_sessions(digest) ON DELETE CASCADE,
                expires INTEGER NOT NULL
            );
            """)
        self.db.chmod(0o600)

    @contextmanager
    def connection(self):
        c = sqlite3.connect(self.db, timeout=5)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        try:
            with c:
                yield c
        finally:
            c.close()

    @staticmethod
    def digest(token):
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    def provision(self, name, profile):
        if profile not in PROFILES or not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            raise ValueError("Empresa o perfil inválido")
        tenant_id = secrets.token_hex(16)
        with self.connection() as c:
            c.execute("INSERT INTO tenants(id,name,profile) VALUES(?,?,?)", (tenant_id,name.strip(),profile))
        return tenant_id

    def issue(self, tenant_id, role):
        if role not in ROLES:
            raise ValueError("Rol inválido")
        token = secrets.token_urlsafe(32)
        credential_id = secrets.token_hex(16)
        with self.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            tenant = c.execute("SELECT id FROM tenants WHERE id=? AND active=1",(tenant_id,)).fetchone()
            if not tenant:
                raise AuthorizationError("Empresa no disponible")
            c.execute("INSERT INTO credentials(id,tenant_id,role,digest) VALUES(?,?,?,?)",
                      (credential_id,tenant_id,role,self.digest(token)))
        return credential_id, token

    def authenticate(self, token, profile, role):
        if isinstance(token,str) and token.startswith("ms_"):
            if profile!="fitness" or role!="admin" or not re.fullmatch(r"ms_[A-Za-z0-9_-]{43}",token):
                raise AuthorizationError("No autorizado")
            with self.connection() as c:
                stamp=int(time.time())
                r=c.execute("""SELECT t.id AS tenant_id,t.profile,k.role,k.id AS credential_id
                    FROM manager_access a JOIN manager_sessions s ON a.session_digest=s.digest
                    JOIN credentials k ON s.credential_id=k.id JOIN tenants t ON k.tenant_id=t.id
                    WHERE a.digest=? AND a.expires>? AND s.expires>? AND k.active=1 AND t.active=1
                    AND t.profile='fitness' AND k.role='admin'""",(self.digest(token),stamp,stamp)).fetchone()
            if not r:raise AuthorizationError("No autorizado")
            return Principal(**dict(r))
        if (not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",token)
            or profile not in PROFILES or role not in ROLES):
            raise AuthorizationError("No autorizado")
        with self.connection() as c:
            r = c.execute("""
                SELECT t.id AS tenant_id,t.profile,k.role,k.id AS credential_id
                FROM credentials k JOIN tenants t ON t.id=k.tenant_id
                WHERE k.digest=? AND k.active=1 AND t.active=1
                AND t.profile=? AND k.role=?
            """,(self.digest(token),profile,role)).fetchone()
        if not r:
            raise AuthorizationError("No autorizado")
        return Principal(**dict(r))

    def revoke(self, credential_id):
        with self.connection() as c:
            return c.execute("UPDATE credentials SET active=0 WHERE id=? AND active=1",
                             (credential_id,)).rowcount == 1

    def disable(self, tenant_id):
        with self.connection() as c:
            return c.execute("UPDATE tenants SET active=0 WHERE id=? AND active=1",
                             (tenant_id,)).rowcount == 1

    def fitness_service(self, principal):
        # This is an internal factory, not an authentication API.
        # The Principal must be produced by authenticate on each request.
        if (not isinstance(principal, Principal) or principal.profile != "fitness"
            or not re.fullmatch(r"[0-9a-f]{32}", principal.tenant_id)):
            raise AuthorizationError("Perfil no autorizado")
        with self.connection() as c:
            r = c.execute("""
                SELECT 1 FROM tenants t JOIN credentials k ON k.tenant_id=t.id
                WHERE t.id=? AND t.active=1 AND t.profile='fitness'
                AND k.id=? AND k.role=? AND k.active=1
            """,(principal.tenant_id,principal.credential_id,principal.role)).fetchone()
        if not r:
            raise AuthorizationError("No autorizado")
        directory = self.root / principal.tenant_id
        directory.mkdir(mode=0o700, exist_ok=True)
        db = directory / "fitness.sqlite3"
        service = FitnessBusiness(db)
        db.chmod(0o600)
        return service
