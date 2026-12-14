"""Supervised 1:1 facial pilot. No images or embeddings accepted by server.
Client results are untrusted; human confirmation is required for attendance.
"""
import hashlib
import secrets
import time
from pathlib import Path
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse, HTMLResponse, FileResponse
from pydantic import BaseModel, Field, StrictBool
from fitness.tenancy import AuthorizationError
from fitness.business import BusinessError, now
from fitness.members import Members,today
from fitness.live_pairing import Pairings,COOKIE

ORIGIN="https://lukmi.chatgo.ia.bo"
HEADERS={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
ASSETS={"face-api.min.js","tiny_face_detector_model-weights_manifest.json","tiny_face_detector_model-shard1",
    "face_landmark_68_tiny_model-weights_manifest.json","face_landmark_68_tiny_model-shard1",
    "face_recognition_model-weights_manifest.json","face_recognition_model-shard1","face_recognition_model-shard2"}

def digest(s):return hashlib.sha256(s.encode()).hexdigest()

class FacePilot:
    def __init__(self,service):
        self.s=service
        Members(service)
        with service.connection() as c:
            c.executescript("""CREATE TABLE IF NOT EXISTS face_enrollment_tickets(
                digest TEXT PRIMARY KEY,member_id TEXT NOT NULL REFERENCES members(id),expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS face_pilot_requests(
                request_id TEXT PRIMARY KEY REFERENCES attendance_requests(id),source TEXT NOT NULL,
                verified_by TEXT,verified_at TEXT);
            """)
    def ticket(self,ref):
        self.s.ident(ref)
        code=secrets.token_urlsafe(16)
        with self.s.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            m=c.execute("SELECT id FROM members WHERE reference=? AND active=1",(ref,)).fetchone()
            if not m:raise BusinessError("Socio no disponible")
            c.execute("DELETE FROM face_enrollment_tickets WHERE expires<=? OR member_id=?",(int(time.time()),m["id"]))
            c.execute("INSERT INTO face_enrollment_tickets VALUES(?,?,?)",(digest(code),m["id"],int(time.time())+300))
        return {"code":code,"expires_seconds":300}
    def redeem(self,ref,code,consent):
        self.s.ident(ref)
        if not consent:raise BusinessError("Se requiere autorización voluntaria")
        with self.s.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            m=c.execute("""SELECT t.digest FROM face_enrollment_tickets t JOIN members m ON t.member_id=m.id
                WHERE t.digest=? AND m.reference=? AND m.active=1 AND t.expires>?""",(digest(code),ref,int(time.time()))).fetchone()
            if not m:raise BusinessError("Código inválido o vencido")
            c.execute("DELETE FROM face_enrollment_tickets WHERE digest=?",(m["digest"],))
        return {"ok":True}
    def request(self,ref,source):
        self.s.ident(ref)
        if source not in ("manual","face_local_unverified"):raise BusinessError("Método inválido")
        day=today().isoformat()
        with self.s.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            m=c.execute("SELECT id FROM members WHERE reference=? AND active=1",(ref,)).fetchone()
            if not m:raise BusinessError("Consulta en recepción")
            if not c.execute("SELECT 1 FROM membership_periods WHERE member_id=? AND starts<=? AND ends>=?",(m["id"],day,day)).fetchone():
                raise BusinessError("Consulta la vigencia en recepción")
            recent=c.execute("""SELECT a.id FROM attendance_requests a JOIN face_pilot_requests f ON f.request_id=a.id
                WHERE a.reference=? AND a.status IN ('pending_verification','verified')
                AND a.created>=? ORDER BY a.created DESC LIMIT 1""",
                (ref,__import__("datetime").datetime.fromtimestamp(time.time()-300,__import__("datetime").timezone.utc).isoformat())).fetchone()
            if recent:return {"id":recent["id"],"status":"pending_review"}
            key=secrets.token_urlsafe(24)
            c.execute("INSERT INTO attendance_requests VALUES(?,?,?,?)",(key,ref,"pending_verification",now()))
            c.execute("INSERT INTO face_pilot_requests(request_id,source) VALUES(?,?)",(key,source))
        return {"id":key,"status":"pending_review"}
    def confirm(self,key,actor,confirmed):
        self.s.ident(key)
        if not confirmed:raise BusinessError("Confirma identidad presencial")
        day=today().isoformat()
        with self.s.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            a=c.execute("""SELECT a.* FROM attendance_requests a JOIN face_pilot_requests f ON f.request_id=a.id
                WHERE a.id=? AND a.status='pending_verification'""",(key,)).fetchone()
            if not a:raise BusinessError("Solicitud no disponible")
            if not c.execute("""SELECT 1 FROM members m JOIN membership_periods v ON v.member_id=m.id
                WHERE m.reference=? AND m.active=1 AND v.starts<=? AND v.ends>=?""",(a["reference"],day,day)).fetchone():
                raise BusinessError("Membresía no vigente")
            c.execute("UPDATE attendance_requests SET status='verified' WHERE id=?",(key,))
            c.execute("UPDATE face_pilot_requests SET verified_by=?,verified_at=? WHERE request_id=?",(actor,now(),key))
        return {"status":"verified","access_authorized":False}

class Ref(BaseModel):
    reference:str=Field(min_length=1,max_length=64)
class Redeem(Ref):
    code:str=Field(min_length=22,max_length=22)
    consent:StrictBool
class Checkin(Ref):
    source:str=Field(pattern="^(manual|face_local_unverified)$")
class Confirm(BaseModel):
    confirmed:StrictBool

def build_face_admin_router(registry):
    router=APIRouter()
    def op(token,fn):
        try:
            p=registry.authenticate(token,"fitness","admin")
            return JSONResponse(fn(FacePilot(registry.fitness_service(p)),p),headers=HEADERS)
        except AuthorizationError:raise HTTPException(401,"No autorizado") from None
        except BusinessError as e:raise HTTPException(400,str(e)) from None
    @router.post("/admin/face/ticket")
    def ticket(body:Ref,x_admin_token:str=Header("")):
        return op(x_admin_token,lambda f,p:f.ticket(body.reference))
    @router.post("/admin/face/confirm/{key}")
    def confirm(key:str,body:Confirm,x_admin_token:str=Header("")):
        return op(x_admin_token,lambda f,p:f.confirm(key,p.credential_id,body.confirmed))
    return router

def build_face_device_router(registry):
    router=APIRouter(prefix="/live/face")
    pairings=Pairings(registry)
    def principal(request,post=False):
        if post and request.headers.get("origin")!=ORIGIN:raise HTTPException(403,"Origen no autorizado")
        try:return pairings.resolve(request.cookies.get(COOKIE))
        except AuthorizationError:raise HTTPException(401,"Tablet no activada") from None
    def op(request,fn):
        p=principal(request,True)
        try:return JSONResponse(fn(FacePilot(registry.fitness_service(p)),p),headers=HEADERS)
        except AuthorizationError:raise HTTPException(401,"No autorizado") from None
        except BusinessError as e:raise HTTPException(400,str(e)) from None
    @router.get("/")
    def page(request:Request):
        principal(request)
        return HTMLResponse(Path(__file__).with_name("face_pilot.html").read_text(),headers=HEADERS|{
            "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "Referrer-Policy":"no-referrer"})
    @router.get("/app.js")
    def script(request:Request):
        principal(request)
        return FileResponse(Path(__file__).with_name("face_pilot.js"),media_type="application/javascript",headers=HEADERS)
    @router.get("/assets/{name}")
    def asset(name:str,request:Request):
        principal(request)
        if name not in ASSETS:raise HTTPException(404)
        path=registry.root.parent/"face-assets"/name
        if not path.is_file():raise HTTPException(503,"Modelos no instalados")
        return FileResponse(path,media_type="application/javascript" if name.endswith(".js") else "application/json" if name.endswith(".json") else "application/octet-stream",headers={"Cache-Control":"private,max-age=86400","X-Content-Type-Options":"nosniff"})
    @router.get("/status")
    def status(request:Request):
        p=principal(request)
        return JSONResponse({"scope":digest(p.tenant_id+":"+p.credential_id)},headers=HEADERS)
    @router.post("/enroll")
    def enroll(body:Redeem,request:Request):
        return op(request,lambda f,p:f.redeem(body.reference,body.code,body.consent))
    @router.post("/checkin")
    def checkin(body:Checkin,request:Request):
        return op(request,lambda f,p:f.request(body.reference,body.source))
    return router
