"""Persistent browser pairing; opaque credentials never exposed to JavaScript."""
import hashlib
import re
import secrets
import time
from fitness.tenancy import AuthorizationError, Principal

COOKIE="lukmi_fitness_device"
PATH="/lukmi-ai/v1/fitness/business/live/"
TTL=30*86400

class Pairings:
    def __init__(self, registry):
        self.registry=registry
        with registry.connection() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS live_pairings(
                digest TEXT PRIMARY KEY, credential_id TEXT NOT NULL REFERENCES credentials(id),
                expires INTEGER NOT NULL
            )""")
            c.execute("""CREATE TABLE IF NOT EXISTS live_activation_tickets(
                digest TEXT PRIMARY KEY, credential_id TEXT NOT NULL REFERENCES credentials(id),
                expires INTEGER NOT NULL
            )""")
    @staticmethod
    def digest(value):
        if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",value):
            raise AuthorizationError("Dispositivo no activado")
        return hashlib.sha256(value.encode("ascii")).hexdigest()
    def create(self, token, old=None):
        p=self.registry.authenticate(token,"fitness","device")
        value=secrets.token_urlsafe(32)
        with self.registry.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM live_pairings WHERE expires<=?",(int(time.time()),))
            if old:
                try: c.execute("DELETE FROM live_pairings WHERE digest=?",(self.digest(old),))
                except AuthorizationError: pass
            c.execute("INSERT INTO live_pairings VALUES(?,?,?)",(self.digest(value),p.credential_id,int(time.time())+TTL))
        return value
    def resolve(self,value):
        with self.registry.connection() as c:
            r=c.execute("""SELECT t.id AS tenant_id,t.profile,k.role,k.id AS credential_id
                FROM live_pairings b JOIN credentials k ON k.id=b.credential_id
                JOIN tenants t ON t.id=k.tenant_id WHERE b.digest=? AND b.expires>?
                AND k.active=1 AND t.active=1 AND k.role='device' AND t.profile='fitness'""",
                (self.digest(value),int(time.time()))).fetchone()
        if not r: raise AuthorizationError("Dispositivo no activado")
        return Principal(**dict(r))
    def remove(self,value):
        try: digest=self.digest(value)
        except AuthorizationError: return
        with self.registry.connection() as c:
            c.execute("DELETE FROM live_pairings WHERE digest=?",(digest,))

    def issue_ticket(self, token):
        p=self.registry.authenticate(token,"fitness","device")
        value=secrets.token_urlsafe(32)
        with self.registry.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM live_activation_tickets WHERE expires<=? OR credential_id=?",(int(time.time()),p.credential_id))
            c.execute("INSERT INTO live_activation_tickets VALUES(?,?,?)",(self.digest(value),p.credential_id,int(time.time())+300))
        return value

    def redeem_ticket(self, ticket, old=None):
        digest=self.digest(ticket)
        value=secrets.token_urlsafe(32)
        stamp=int(time.time())
        with self.registry.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            r=c.execute("""SELECT k.id FROM live_activation_tickets a
                JOIN credentials k ON k.id=a.credential_id JOIN tenants t ON t.id=k.tenant_id
                WHERE a.digest=? AND a.expires>? AND k.active=1 AND t.active=1
                AND k.role='device' AND t.profile='fitness'""",(digest,stamp)).fetchone()
            if not r: raise AuthorizationError("Enlace vencido o utilizado")
            c.execute("DELETE FROM live_activation_tickets WHERE digest=?",(digest,))
            if old:
                try: c.execute("DELETE FROM live_pairings WHERE digest=?",(self.digest(old),))
                except AuthorizationError: pass
            c.execute("INSERT INTO live_pairings VALUES(?,?,?)",(self.digest(value),r["id"],stamp+TTL))
        return value
