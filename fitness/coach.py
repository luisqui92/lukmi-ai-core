"""Tenant-local daily coaching preferences and preview. No WhatsApp transport."""
import re
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictBool
from fitness.business import BusinessError, now
from fitness.members import Members
from fitness.tenancy import AuthorizationError

class CoachInput(BaseModel):
    enabled:StrictBool
    consent_confirmed:StrictBool=False
    reminder_time:str=Field(default="08:00",min_length=5,max_length=5)
    weekdays:list[int]=Field(default_factory=lambda:[1,2,3,4,5],max_length=7)

class Coach:
    def __init__(self,service):
        self.service=service
        Members(service)
        with service.connection() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS coach_preferences(
                member_id TEXT PRIMARY KEY REFERENCES members(id),
                enabled INTEGER NOT NULL,
                reminder_time TEXT NOT NULL,
                weekdays TEXT NOT NULL,
                updated TEXT NOT NULL,
                updated_by TEXT NOT NULL
            )""")
    def configure(self,reference,body,actor):
        self.service.ident(reference)
        if body.enabled and not body.consent_confirmed:
            raise BusinessError("Se requiere consentimiento explícito para recordatorios")
        if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",body.reminder_time):
            raise BusinessError("Horario inválido")
        if not body.weekdays or any(type(x) is not int or x not in range(1,8) for x in body.weekdays):
            raise BusinessError("Días inválidos")
        days=",".join(str(x) for x in sorted(set(body.weekdays)))
        with self.service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            member=c.execute("SELECT id FROM members WHERE reference=? AND active=1",(reference,)).fetchone()
            if not member:raise BusinessError("Socio no disponible")
            c.execute("""INSERT INTO coach_preferences VALUES(?,?,?,?,?,?)
                ON CONFLICT(member_id) DO UPDATE SET enabled=excluded.enabled,
                reminder_time=excluded.reminder_time,weekdays=excluded.weekdays,
                updated=excluded.updated,updated_by=excluded.updated_by""",
                (member["id"],int(body.enabled),body.reminder_time,days,now(),actor))
        return {"enabled":body.enabled,"reminder_time":body.reminder_time,"weekdays":[int(x) for x in days.split(",")],"delivery_enabled":False}
    def preview(self,at=None):
        local=(at or datetime.now(timezone.utc)).astimezone(timezone(timedelta(hours=-4)))
        day=local.date().isoformat()
        with self.service.connection() as c:
            rows=c.execute("""SELECT m.reference,p.reminder_time,p.weekdays
                FROM coach_preferences p JOIN members m ON m.id=p.member_id
                WHERE p.enabled=1 AND m.active=1
                AND EXISTS(SELECT 1 FROM membership_periods v
                    WHERE v.member_id=m.id AND v.starts<=? AND v.ends>=?)
                ORDER BY p.reminder_time,m.reference LIMIT 501""",(day,day)).fetchall()
        items=[]
        for r in rows[:500]:
            if str(local.isoweekday()) not in r["weekdays"].split(","):continue
            items.append({"reference":r["reference"],"scheduled_local":day+"T"+r["reminder_time"]+":00-04:00",
                "message":"¡Buen día! Tu equipo de Centro Wellness ATLETIKA te recuerda que cada pequeño esfuerzo cuenta. Reserva un momento para moverte, toma agua, come variado y descansa cuando lo necesites. ¿Qué te gustaría entrenar hoy? Si no deseas recibir recordatorios, responde PAUSA.",
                "status":"preview_only"})
        return {"date":day,"delivery_enabled":False,"items":items,"has_more":len(rows)>500}

def build_coach_router(registry):
    router=APIRouter()
    def run(token,fn):
        try:
            p=registry.authenticate(token,"fitness","admin")
            return JSONResponse(fn(Coach(registry.fitness_service(p)),p),headers={"Cache-Control":"no-store"})
        except AuthorizationError:
            raise HTTPException(401,"No autorizado") from None
        except BusinessError as e:
            raise HTTPException(400,str(e)) from None
    @router.put("/admin/coach/{reference}")
    def configure(reference:str,body:CoachInput,x_admin_token:str=Header("")):
        return run(x_admin_token,lambda c,p:c.configure(reference,body,p.credential_id))
    @router.get("/admin/coach/preview")
    def preview(x_admin_token:str=Header("")):
        return run(x_admin_token,lambda c,p:c.preview())
    return router
