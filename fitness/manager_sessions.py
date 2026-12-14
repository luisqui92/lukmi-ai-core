"""Remembered manager session. Opaque cookie, short-lived access keys."""
import re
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
    credential:str=Field(min_length=1,max_length=100)
def require_browser(request):
    if request.headers.get("x-lukmi-session")!="1" or request.headers.get("sec-fetch-site") in ("cross-site","same-site"):
        raise HTTPException(403,"Origen inválido")
    origin=request.headers.get("origin")
    if origin and origin!="https://lukmi.chatgo.ia.bo":
        raise HTTPException(403,"Origen inválido")
class ManagerSessions:
    def __init__(self,registry):self.r=registry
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
        try:cookie=sessions.start(body.credential)
        except AuthorizationError:raise HTTPException(401,"Credencial no válida",headers=HEADERS) from None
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
