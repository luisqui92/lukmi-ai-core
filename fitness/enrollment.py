"""Deterministic enrollment conversation, scoped to an authenticated kiosk.
Pilot: no personal data, no money charged, no membership activation.
"""
import re
import secrets
import time
import unicodedata
from uuid import UUID
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from fitness.business import now, BusinessError
from fitness.tenancy import AuthorizationError

TTL = 120
START = {"quiero inscribirme","quiero registrarme","quiero una membresia","inscribirme","registrarme","quiero contratar un plan"}
PLANS = {"planes","que planes ofrecen","que planes tienen","cuales son los planes","cuanto cuesta","precios","cuanto cuesta la membresia","que precio tiene"}
YES = {"si","si confirmo","confirmo","confirmar","acepto","si quiero","si por favor","correcto"}
NO = {"no","no confirmo","cancelar","cancela","no gracias","mejor no","adios","hasta luego","hasta pronto"}
PAY = {"como pago","y como pago","quiero pagar","pagar","pago","dame el qr","quiero el qr"}
def normalize(text):
    text=unicodedata.normalize("NFKD",text.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]"," ", "".join(c for c in text if not unicodedata.combining(c))).split())

def price(n):
    return str(n//100) if n%100==0 else f"{n//100},{n%100:02d}"

def result(reply, intent, **extra):
    return {"handled":True,"accepted":True,"assistant":"fitness","reply":reply,"intent":intent,"llm_calls":0,"membership_active":False,"payment_confirmed":False,**extra}

class Enrollment:
    def __init__(self, service):
        self.service=service
        with service.connection() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS enrollment_dialogs(
                credential TEXT NOT NULL, session TEXT NOT NULL,
                phase TEXT NOT NULL, plan_id TEXT, amount_minor INTEGER,
                draft_id TEXT REFERENCES drafts(id), updated INTEGER NOT NULL,
                PRIMARY KEY(credential,session)
            )""")
    def turn(self, credential, session, text, *, prepare_payment=False):
        try:
            session=str(UUID(session))
        except (ValueError,TypeError,AttributeError):
            raise BusinessError("Sesión inválida") from None
        command=normalize(text)
        stamp=int(time.time())
        with self.service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM enrollment_dialogs WHERE phase!='done' AND updated<?",(stamp-TTL,))
            row=c.execute("SELECT * FROM enrollment_dialogs WHERE credential=? AND session=?",(credential,session)).fetchone()
            phase=row["phase"] if row else None
            def state(phase,plan=None,amount=None,draft=None):
                c.execute("""INSERT INTO enrollment_dialogs VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(credential,session) DO UPDATE SET phase=excluded.phase,plan_id=excluded.plan_id,
                    amount_minor=excluded.amount_minor,draft_id=excluded.draft_id,updated=excluded.updated
                    """,(credential,session,phase,plan,amount,draft,stamp))
            def catalog():
                plans=c.execute("SELECT id,name,amount_minor FROM plans WHERE active=1 ORDER BY name LIMIT 9").fetchall()
                if not plans:
                    return "No hay planes disponibles. Consulta en recepción."
                listing="; ".join(f'{p["name"]}, {price(p["amount_minor"])} bolivianos, código {p["id"]}' for p in plans[:8])
                return listing+(". Consulta otros planes en recepción." if len(plans)>8 else ".")
            if command in NO:
                if row and phase!="done":
                    c.execute("DELETE FROM enrollment_dialogs WHERE credential=? AND session=?",(credential,session))
                    return result("Solicitud cancelada. No se realizó ningún cobro.","enrollment_cancel")
                return {"handled":False}
            if phase=="done":
                if command in YES or command in START:
                    return result("Tu solicitud ya está registrada. Referencia "+row["draft_id"][:12]+". Completa tus datos en recepción.","enrollment_registered",reference=row["draft_id"][:12])
                if command in PAY:
                    return result("El pago por QR aún no está conectado. Completa el trámite en recepción. No se realizó ningún cobro.","enrollment_payment_pending")
                if command in PLANS:
                    return result(catalog(),"plans")
                return {"handled":False}
            if command in PLANS:
                if phase is None:
                    state("choose")
                return result(catalog()+" Si deseas inscribirte, dime el código del plan.","plans")
            if command in START:
                state("choose")
                return result("Puedo preparar una solicitud sin cobrarte. "+catalog()+" ¿Qué plan deseas?","enrollment_choose")
            if phase=="confirm" and command in YES:
                p=c.execute("SELECT id,name,amount_minor FROM plans WHERE id=? AND active=1",(row["plan_id"],)).fetchone()
                if not p or p["amount_minor"]!=row["amount_minor"]:
                    state("choose")
                    return result("El plan o su precio cambió. "+catalog()+" Elige nuevamente.","enrollment_choose")
                key=secrets.token_urlsafe(24)
                created=now()
                c.execute("INSERT INTO drafts VALUES(?,?,?,?,?,?)",(key,p["id"],p["amount_minor"],"draft",created,created))
                state("done",p["id"],p["amount_minor"],key)
                if prepare_payment:
                    payment=secrets.token_urlsafe(24)
                    c.execute("INSERT INTO payment_requests VALUES(?,?,?,?,?)",(payment,key,p["amount_minor"],"not_connected",created))
                    return result("Solicitud registrada. Referencia "+key[:12]+". Importe: "+price(p["amount_minor"])+" bolivianos. El pago debe completarse en recepción; el QR bancario todavía no está disponible. No se ha realizado ningún cobro.","enrollment_registered",reference=key[:12],payment_status="not_connected",amount_minor=p["amount_minor"],qr=None)
                return result("Solicitud registrada. Tu referencia es "+key[:12]+". Completa tus datos y el pago en recepción. Todavía no tienes una membresía activa.","enrollment_registered",reference=key[:12])
            if phase in ("choose","confirm"):
                candidate=re.sub(r"^(?:quiero (?:el )?(?:plan )?|el plan |plan |el )","",command)
                matches=[p for p in c.execute("SELECT id,name,amount_minor FROM plans WHERE active=1") if candidate in (normalize(p["id"]),normalize(p["name"]))]
                if len(matches)==1:
                    p=matches[0]
                    state("confirm",p["id"],p["amount_minor"])
                    return result("Elegiste "+p["name"]+" por "+price(p["amount_minor"])+" bolivianos. ¿Confirmas que prepare la solicitud? Di sí o no. No se realizará ningún cobro.","enrollment_confirm")
                if command in PAY:
                    return result("Primero confirma la solicitud. El proveedor de pagos aún no está conectado.","enrollment_payment_pending")
                if phase=="confirm" and command in {"que plan","cuanto era","repite"}:
                    return result("El importe es "+price(row["amount_minor"])+" bolivianos. Di sí para confirmar o no para cancelar.","enrollment_confirm")
            if phase=="confirm":
                # An unrelated turn invalidates the pending verbal confirmation.
                state("choose")
            return {"handled":False}

class Turn(BaseModel):
    session_id:str=Field(min_length=36,max_length=36)
    text:str=Field(min_length=1,max_length=250)

def build_enrollment_router(registry):
    router=APIRouter()
    @router.post("/conversation")
    def conversation(body:Turn,x_device_token:str=Header("")):
        try:
            p=registry.authenticate(x_device_token,"fitness","device")
            service=registry.fitness_service(p)
            response=Enrollment(service).turn(p.credential_id,body.session_id,body.text)
            return JSONResponse(response,headers={"Cache-Control":"no-store"})
        except AuthorizationError:
            raise HTTPException(401,"No autorizado") from None
        except BusinessError as e:
            raise HTTPException(400,str(e)) from None
    return router
