"""Admin-managed kiosk activation. No admin credential is passed to the kiosk."""
import re,secrets,time
from fastapi import APIRouter,Header,HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field
from fitness.tenancy import AuthorizationError
from fitness.live_pairing import Pairings
from fitness.face_pilot import ASSETS,FacePilot

HEADERS={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
class DeviceInput(BaseModel):
    name:str=Field(min_length=1,max_length=80)

def build_device_admin_router(registry):
    router=APIRouter()
    Pairings(registry)
    with registry.connection() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS manager_devices(
          credential_id TEXT PRIMARY KEY REFERENCES credentials(id),name TEXT NOT NULL,created INTEGER NOT NULL)""")
    def principal(token):
        try:return registry.authenticate(token,"fitness","admin")
        except AuthorizationError:raise HTTPException(401,"No autorizado",headers=HEADERS) from None
    @router.get("/admin/devices")
    def devices(x_admin_token:str=Header("")):
        p=principal(x_admin_token)
        stamp=int(time.time())
        with registry.connection() as c:
            rows=c.execute("""SELECT k.id,d.name,d.created,k.active,
                EXISTS(SELECT 1 FROM live_pairings b WHERE b.credential_id=k.id AND b.expires>?) AS paired
                FROM manager_devices d JOIN credentials k ON d.credential_id=k.id
                WHERE k.tenant_id=? AND k.role='device' ORDER BY d.created DESC LIMIT 100""",(stamp,p.tenant_id)).fetchall()
        assets=registry.root.parent/"face-assets"
        return JSONResponse({"items":[dict(r) for r in rows],"face_assets_ready":all((assets/n).is_file() for n in ASSETS)},headers=HEADERS)
    @router.post("/admin/devices")
    def create(body:DeviceInput,x_admin_token:str=Header("")):
        p=principal(x_admin_token);name=body.name.strip()
        if not name:raise HTTPException(400,"Nombre requerido")
        key=secrets.token_hex(16);ticket=secrets.token_urlsafe(32);stamp=int(time.time())
        with registry.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("""SELECT count(*) FROM manager_devices d JOIN credentials k ON k.id=d.credential_id
                WHERE k.tenant_id=? AND k.active=1""",(p.tenant_id,)).fetchone()[0]>=10:
                raise HTTPException(409,"Máximo diez dispositivos activos")
            c.execute("INSERT INTO credentials(id,tenant_id,role,digest) VALUES(?,?,?,?)",
                      (key,p.tenant_id,"device",registry.digest(secrets.token_urlsafe(32))))
            c.execute("INSERT INTO manager_devices VALUES(?,?,?)",(key,name,stamp))
            c.execute("INSERT INTO live_activation_tickets VALUES(?,?,?)",(registry.digest(ticket),key,stamp+300))
        return JSONResponse({"id":key,"ticket":ticket,"expires_seconds":300},headers=HEADERS)
    @router.delete("/admin/devices/{key}")
    def revoke(key:str,x_admin_token:str=Header("")):
        p=principal(x_admin_token)
        if not re.fullmatch(r"[0-9a-f]{32}",key):raise HTTPException(404)
        with registry.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("""UPDATE credentials SET active=0 WHERE id=? AND tenant_id=? AND role='device'
                AND id IN (SELECT credential_id FROM manager_devices) AND active=1""",(key,p.tenant_id)).rowcount:
                raise HTTPException(404,"Dispositivo no disponible")
            c.execute("DELETE FROM live_activation_tickets WHERE credential_id=?",(key,))
            c.execute("DELETE FROM live_pairings WHERE credential_id=?",(key,))
        return JSONResponse({"revoked":True},headers=HEADERS)
    @router.get("/admin/face/registrations")
    def registrations(x_admin_token:str=Header("")):
        p=principal(x_admin_token)
        s=registry.fitness_service(p);FacePilot(s)
        with s.connection() as c:
            rows=c.execute("""SELECT m.reference,g.expires FROM face_auto_grants g JOIN members m ON m.id=g.member_id
              WHERE g.expires>? AND m.active=1 ORDER BY g.expires DESC LIMIT 100""",(int(time.time()),)).fetchall()
        return JSONResponse({"items":[dict(r) for r in rows]},headers=HEADERS)
    return router
