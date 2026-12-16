"""Explicitly addressed Fitness messages; no clinical data or outbound network calls.

The existing verified WhatsApp webhook must forward ONLY GYM-prefixed text
messages to this route with a dedicated, tenant-scoped device credential.
It remains responsible for the provider reply and delivery retries.
"""
import hashlib
import re
import secrets
import time
from datetime import datetime, timezone
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictInt
from fitness.business import BusinessError
from fitness.coach import Coach
from fitness.enrollment import normalize
from fitness.members import today
from fitness.coach_intents import intent
from fitness.reception_info import get_info
from fitness.tenancy import AuthorizationError

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

class RelayInput(BaseModel):
    sender:str=Field(pattern=r"^[1-9][0-9]{7,14}$")
    message_id:str=Field(min_length=1,max_length=256)
    timestamp:StrictInt
    text:str=Field(min_length=1,max_length=500)

class WhatsAppCoach:
    def __init__(self,service):
        self.service=service
        Coach(service)
        with service.connection() as c:
            c.executescript("""CREATE TABLE IF NOT EXISTS coach_invites(
                code_hash TEXT PRIMARY KEY,member_id TEXT NOT NULL REFERENCES members(id),
                expires INTEGER NOT NULL,used INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS coach_links(
                member_id TEXT PRIMARY KEY REFERENCES members(id),
                sender TEXT UNIQUE NOT NULL,linked_at TEXT NOT NULL,
                goal TEXT NOT NULL DEFAULT '',last_training TEXT
            );
            CREATE TABLE IF NOT EXISTS coach_seen(
                id_hash TEXT PRIMARY KEY,created INTEGER NOT NULL
            );""")
    def invite(self,reference):
        self.service.ident(reference)
        code=secrets.token_urlsafe(16)
        with self.service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            m=c.execute("SELECT id FROM members WHERE reference=? AND active=1",(reference,)).fetchone()
            if not m:raise BusinessError("Socio no disponible")
            if c.execute("SELECT 1 FROM coach_links WHERE member_id=?",(m["id"],)).fetchone():
                raise BusinessError("El socio ya está vinculado")
            c.execute("DELETE FROM coach_invites WHERE member_id=? OR expires<?",(m["id"],int(time.time())))
            c.execute("INSERT INTO coach_invites VALUES(?,?,?,0)",(digest(code),m["id"],int(time.time())+600))
        return {"message":"GYM ALTA "+code,"expires_seconds":600}
    def revoke(self,reference):
        self.service.ident(reference)
        with self.service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            m=c.execute("SELECT id FROM members WHERE reference=?",(reference,)).fetchone()
            if not m:raise BusinessError("Socio no disponible")
            c.execute("DELETE FROM coach_links WHERE member_id=?",(m["id"],))
            c.execute("DELETE FROM coach_invites WHERE member_id=?",(m["id"],))
            c.execute("UPDATE coach_preferences SET enabled=0 WHERE member_id=?",(m["id"],))
        return {"unlinked":True}
    def receive(self,body,*,dedicated=False):
        raw=body.text.strip()
        # A linked sender may still be a patient. Never infer routing from identity.
        addressed=bool(re.match(r"(?i)^GYM(?:\s|$)",raw))
        if not addressed and not dedicated:return {"handled":False}
        cmd=raw[3:].strip() if addressed else raw
        normalized=intent(cmd)
        if normalized:cmd=normalized
        if normalize(cmd) in {"activar recordatorios","acepto recordatorios diarios","acepto recordatorios"}:cmd="RECORDATORIOS ON"
        if normalize(cmd) in {"stop","cancelar recordatorios","no mas recordatorios","no quiero recordatorios","dejar de recibir recordatorios"}:cmd="PAUSA"
        stamp=int(time.time())
        if body.timestamp<stamp-300 or body.timestamp>stamp+60:
            return {"handled":True,"reply":None,"status":"expired"}
        def reply(text):return {"handled":True,"reply":text,"status":"reply_ready"}
        with self.service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM coach_seen WHERE created<?",(stamp-86400,))
            if not c.execute("INSERT OR IGNORE INTO coach_seen VALUES(?,?)",(digest(body.message_id),stamp)).rowcount:
                return {"handled":True,"reply":None,"status":"duplicate"}
            linked=c.execute("""SELECT l.*,m.active FROM coach_links l JOIN members m ON m.id=l.member_id WHERE l.sender=?""",(body.sender,)).fetchone()
            if cmd.upper()=="BAJA":
                if linked:
                    c.execute("DELETE FROM coach_links WHERE member_id=?",(linked["member_id"],))
                    c.execute("UPDATE coach_preferences SET enabled=0 WHERE member_id=?",(linked["member_id"],))
                return reply("LUKMI Fitness: acompañamiento desactivado. No recibirás recordatorios del gimnasio.")
            match=re.fullmatch(r"(?i)ALTA ([A-Za-z0-9_-]{22})",cmd)
            if match:
                inv=c.execute("""SELECT i.*,m.active FROM coach_invites i JOIN members m ON m.id=i.member_id
                    WHERE i.code_hash=? AND i.used=0 AND i.expires>=?""",(digest(match.group(1)),stamp)).fetchone()
                if not inv or not inv["active"] or linked or c.execute("SELECT 1 FROM coach_links WHERE member_id=?",(inv["member_id"],)).fetchone():
                    return reply("LUKMI Fitness: código inválido o ya utilizado. Consulta en recepción.")
                c.execute("UPDATE coach_invites SET used=1 WHERE code_hash=?",(inv["code_hash"],))
                c.execute("INSERT INTO coach_links(member_id,sender,linked_at) VALUES(?,?,?)",(inv["member_id"],body.sender,datetime.now(timezone.utc).isoformat()))
                return reply("LUKMI Fitness: número vinculado para consultas del gimnasio. Puedes preguntar por tu membresía, rutinas o beneficios. Si deseas recibir un recordatorio diario de entrenamiento y alimentación, escribe ACTIVAR RECORDATORIOS. Puedes pausarlos cuando quieras. Escribe BAJA para desvincular tu número en el modo exclusivo del gimnasio.")
            if cmd.upper()=="PLANES":
                rows=c.execute("SELECT name,amount_minor FROM plans WHERE active=1 ORDER BY amount_minor LIMIT 8").fetchall()
                from fitness.enrollment import price
                return reply("LUKMI Fitness: "+("\n".join(r["name"]+": "+price(r["amount_minor"])+" Bs" for r in rows) if rows else "Consulta los planes en recepción.")+" Para inscribirte, acércate a recepción.")
            public_query=normalize(cmd)
            field=next((key for key,words in {
                "hours":("horario","horarios","abren","cierran","hora abren","hora cierran"),
                "location":("ubicacion","direccion","donde estan","donde queda","como llegar"),
                "services":("servicios","clases","que clases","que ofrecen"),
                "requirements":("requisitos","como me inscribo","como inscribirme","que necesito para inscribirme"),
                "payment":("medios de pago","como pago","como pagar","aceptan qr")
            }.items() if any(word in public_query for word in words)),None)
            if field:
                info=get_info(self.service)
                return reply((info["name"] or "Centro Wellness ATLETIKA")+": "+(info[field] or "Ese dato todavía no está confirmado. Consulta en recepción.")+(" El pago debe verificarse en recepción." if field=="payment" else ""))
            if not linked or not linked["active"]:
                return reply("LUKMI Fitness: solicita tu código de vinculación en recepción. No compartas datos personales por este chat.")
            if cmd.upper()=="ALIMENTACION":
                return reply("Para acompañar tu entrenamiento, prioriza comidas variadas, suficiente agua y descanso. Si necesitas un plan alimentario personalizado, consulta a un nutricionista.")
            member=linked["member_id"]
            day=today().isoformat()
            if cmd.upper()=="RECORDATORIOS ON":
                c.execute("""INSERT INTO coach_preferences VALUES(?,1,'08:00','1,2,3,4,5,6,7',?,?)
                    ON CONFLICT(member_id) DO UPDATE SET enabled=1,updated=excluded.updated,updated_by=excluded.updated_by""",(member,datetime.now(timezone.utc).isoformat(),"whatsapp-explicit-daily-opt-in"))
                return reply("Aceptaste recibir un recordatorio diario de Centro Wellness ATLETIKA. Puedes escribir PAUSA en cualquier momento para detenerlos. El envío depende de que el servicio esté habilitado.")
            if cmd.upper()=="MEMBRESIA":
                r=c.execute("SELECT max(ends) FROM membership_periods WHERE member_id=? AND starts<=? AND ends>=?",(member,day,day)).fetchone()[0]
                return reply("LUKMI Fitness: vigencia registrada hasta "+r+"." if r else "LUKMI Fitness: no tienes un periodo vigente registrado. Consulta en recepción.")
            if cmd.upper()=="BENEFICIOS":
                rows=c.execute("SELECT title,terms FROM benefits WHERE active=1 ORDER BY title LIMIT 5").fetchall()
                return reply("LUKMI Fitness: "+("\n".join(r["title"]+": "+r["terms"] for r in rows)[:3000] if rows else "No hay beneficios disponibles."))
            if cmd.upper()=="ENTRENE":
                c.execute("UPDATE coach_links SET last_training=? WHERE member_id=?",(day,member))
                return reply("LUKMI Fitness: registré tu entrenamiento de hoy como autoinformado. No equivale a asistencia verificada. ¡Recuerda descansar e hidratarte!")
            goals={"FUERZA":"fuerza","RESISTENCIA":"resistencia","MOVILIDAD":"movilidad"}
            goal=re.fullmatch(r"(?i)OBJETIVO (FUERZA|RESISTENCIA|MOVILIDAD)",cmd)
            if goal:
                value=goals[goal.group(1).upper()]
                c.execute("UPDATE coach_links SET goal=? WHERE member_id=?",(value,member))
                return reply("LUKMI Fitness: guardé tu objetivo de "+value+". Revisa tu rutina con tu entrenador.")
            if cmd.upper()=="RUTINA":
                goal=linked["goal"]
                return reply("LUKMI Fitness: "+({"fuerza":"Prioriza técnica y descansos entre series.","resistencia":"Ajusta la intensidad a tu nivel y alterna con recuperación.","movilidad":"Realiza movimientos suaves dentro de un rango cómodo."}.get(goal,"Elige primero un objetivo con GYM OBJETIVO FUERZA, RESISTENCIA o MOVILIDAD."))+" Tu entrenador debe definir las cargas y ejercicios adecuados.")
            if cmd.upper()=="PAUSA":
                c.execute("UPDATE coach_preferences SET enabled=0 WHERE member_id=?",(member,))
                return reply("LUKMI Fitness: recordatorios pausados. Consulta en recepción para reactivarlos.")
            return reply("LUKMI Fitness: puedo ayudarte con planes, tu membresía, objetivos de entrenamiento y beneficios. Por ejemplo: ¿Cuándo vence mi membresía? o ¿Qué descuentos tengo?"+("" if dedicated else " Empieza tu mensaje con GYM."))

def build_whatsapp_coach_router(registry):
    router=APIRouter()
    def run(token,role,fn):
        try:
            p=registry.authenticate(token,"fitness",role)
            return JSONResponse(fn(WhatsAppCoach(registry.fitness_service(p))),headers={"Cache-Control":"no-store"})
        except AuthorizationError:
            raise HTTPException(401,"No autorizado") from None
        except BusinessError as e:
            raise HTTPException(400,str(e)) from None
    @router.post("/admin/coach/{reference}/invite")
    def invite(reference:str,x_admin_token:str=Header("")):
        return run(x_admin_token,"admin",lambda c:c.invite(reference))
    @router.delete("/admin/coach/{reference}/link")
    def revoke(reference:str,x_admin_token:str=Header("")):
        return run(x_admin_token,"admin",lambda c:c.revoke(reference))
    @router.post("/coach/relay")
    def relay(body:RelayInput,x_device_token:str=Header("")):
        return run(x_device_token,"device",lambda c:c.receive(body))
    return router
