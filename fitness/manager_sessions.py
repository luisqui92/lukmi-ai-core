"""Remembered manager session. Opaque cookie, short-lived access keys."""
import re
import hashlib
import hmac
import secrets
import time
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from fitness.tenancy import AuthorizationError
COOKIE="__Secure-lukmi-fitness-session"
COOKIE_PATH="/lukmi-ai/v1/fitness/business/session"
LIFETIME=7*86400
ACCESS_LIFETIME=900
HEADERS={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
class Login(BaseModel):
    username:str=Field(min_length=1,max_length=80)
    password:str=Field(min_length=1,max_length=128)
def require_browser(request):
    if request.headers.get("x-lukmi-session")!="1" or request.headers.get("sec-fetch-site") in ("cross-site","same-site"):
        raise HTTPException(403,"Origen inválido")
    origin=request.headers.get("origin")
    if origin and origin!="https://lukmi.chatgo.ia.bo":
        raise HTTPException(403,"Origen inválido")
class ManagerSessions:
    def __init__(self,registry):
        self.r=registry
        with self.r.connection() as c:
            c.executescript("""CREATE TABLE IF NOT EXISTS manager_password(
                id INTEGER PRIMARY KEY CHECK(id=1),username TEXT NOT NULL,
                credential_id TEXT NOT NULL REFERENCES credentials(id),
                salt BLOB NOT NULL,verifier BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS manager_login_limit(
                id INTEGER PRIMARY KEY CHECK(id=1),window INTEGER NOT NULL,attempts INTEGER NOT NULL);""")
    @staticmethod
    def password_hash(password,salt):
        return hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,600000)
    def configure_password(self,credential,username,password):
        p=self.r.authenticate(credential,"fitness","admin")
        username=username.strip().casefold()
        if not 1<=len(username)<=80 or not 10<=len(password)<=128:
            raise ValueError("Usuario o contraseña inválidos (mínimo 10 caracteres)")
        salt=secrets.token_bytes(32)
        verifier=self.password_hash(password,salt)
        with self.r.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT credential_id FROM manager_password WHERE id=1").fetchone()
            if old:c.execute("DELETE FROM manager_sessions WHERE credential_id=?",(old["credential_id"],))
            c.execute("DELETE FROM manager_sessions WHERE credential_id=?",(p.credential_id,))
            c.execute("INSERT OR REPLACE INTO manager_password VALUES(1,?,?,?,?)",(username,p.credential_id,salt,verifier))
            c.execute("DELETE FROM manager_login_limit")
    def login_password(self,username,password):
        stamp=int(time.time())
        with self.r.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            limit=c.execute("SELECT window,attempts FROM manager_login_limit WHERE id=1").fetchone()
            if limit and stamp-limit["window"]<300 and limit["attempts"]>=10:
                raise AuthorizationError("No autorizado")
            if not limit or stamp-limit["window"]>=300:
                c.execute("INSERT OR REPLACE INTO manager_login_limit VALUES(1,?,1)",(stamp,))
            else:c.execute("UPDATE manager_login_limit SET attempts=attempts+1 WHERE id=1")
            row=c.execute("SELECT * FROM manager_password WHERE id=1").fetchone()
        if not row:raise AuthorizationError("No autorizado")
        verifier=self.password_hash(password,row["salt"])
        if username.strip().casefold()!=row["username"] or not hmac.compare_digest(verifier,row["verifier"]):
            raise AuthorizationError("No autorizado")
        cookie=secrets.token_urlsafe(32)
        with self.r.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            current=c.execute("""SELECT k.id FROM manager_password a JOIN credentials k ON k.id=a.credential_id
                JOIN tenants t ON t.id=k.tenant_id WHERE a.id=1 AND a.verifier=? AND a.credential_id=?
                AND k.active=1 AND k.role='admin' AND t.active=1 AND t.profile='fitness'""",
                (row["verifier"],row["credential_id"])).fetchone()
            if not current:raise AuthorizationError("No autorizado")
            c.execute("DELETE FROM manager_login_limit")
            c.execute("DELETE FROM manager_sessions WHERE expires<=?",(stamp,))
            c.execute("INSERT INTO manager_sessions VALUES(?,?,?)",(self.r.digest(cookie),current["id"],stamp+LIFETIME))
        return cookie
    def start(self,credential):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}",credential):raise AuthorizationError("No autorizado")
        p=self.r.authenticate(credential,"fitness","admin")
        cookie=secrets.token_urlsafe(32);stamp=int(time.time())
        with self.r.connection() as c:
            c.execute("DELETE FROM manager_sessions WHERE expires<=?",(stamp,))
            c.execute("INSERT INTO manager_sessions VALUES(?,?,?)",(self.r.digest(cookie),p.credential_id,stamp+LIFETIME))
        return cookie
    def access(self,cookie):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}",cookie or ""):raise AuthorizationError("No autorizado")
        stamp=int(time.time());digest=self.r.digest(cookie);access="ms_"+secrets.token_urlsafe(32)
        with self.r.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM manager_access WHERE expires<=?",(stamp,))
            s=c.execute("""SELECT s.expires FROM manager_sessions s
                JOIN credentials k ON s.credential_id=k.id JOIN tenants t ON k.tenant_id=t.id
                WHERE s.digest=? AND s.expires>? AND k.active=1 AND t.active=1
                AND k.role='admin' AND t.profile='fitness'""",(digest,stamp)).fetchone()
            if not s:raise AuthorizationError("No autorizado")
            c.execute("INSERT INTO manager_access VALUES(?,?,?)",(self.r.digest(access),digest,min(s["expires"],stamp+ACCESS_LIFETIME)))
        return access
    def close(self,cookie):
        if re.fullmatch(r"[A-Za-z0-9_-]{43}",cookie or ""):
            with self.r.connection() as c:
                c.execute("DELETE FROM manager_sessions WHERE digest=?",(self.r.digest(cookie),))
def build_session_router(registry):
    router=APIRouter(prefix="/session")
    sessions=ManagerSessions(registry)
    def result(cookie):
        try:return JSONResponse({"access":sessions.access(cookie)},headers=HEADERS)
        except AuthorizationError:raise HTTPException(401,"Sesión no válida",headers=HEADERS) from None
    @router.post("/login")
    def login(body:Login,request:Request):
        require_browser(request)
        try:cookie=sessions.login_password(body.username,body.password)
        except AuthorizationError:raise HTTPException(401,"Usuario o contraseña incorrectos",headers=HEADERS) from None
        sessions.close(request.cookies.get(COOKIE,""))
        response=result(cookie)
        response.set_cookie(COOKIE,cookie,max_age=LIFETIME,secure=True,httponly=True,samesite="strict",path=COOKIE_PATH)
        return response
    @router.post("/resume")
    def resume(request:Request):
        require_browser(request)
        return result(request.cookies.get(COOKIE,""))
    @router.post("/logout")
    def logout(request:Request):
        require_browser(request)
        sessions.close(request.cookies.get(COOKIE,""))
        response=JSONResponse({"ok":True},headers=HEADERS)
        response.delete_cookie(COOKIE,path=COOKIE_PATH,secure=True,httponly=True,samesite="strict")
        return response
    return router
