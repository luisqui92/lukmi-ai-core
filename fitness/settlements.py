"""Manual settlement of an externally checked bank transfer. No bank connection."""
from datetime import date
import secrets
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictBool, StrictInt
from fitness.business import BusinessError, now
from fitness.members import Members, today
from fitness.tenancy import AuthorizationError

class SettlementInput(BaseModel):
    bank_reference:str=Field(min_length=1,max_length=64)
    member_reference:str=Field(min_length=1,max_length=64)
    amount_minor:StrictInt
    starts:date
    ends:date
    verified:StrictBool=False

class Settlements:
    def __init__(self,service):
        self.service=service
        Members(service)
        with service.connection() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS manual_settlements(
                payment_id TEXT PRIMARY KEY REFERENCES payment_requests(id),
                bank_reference TEXT UNIQUE NOT NULL,
                period_id TEXT UNIQUE NOT NULL REFERENCES membership_periods(id),
                amount_minor INTEGER NOT NULL,
                verified_by TEXT NOT NULL,
                verified_at TEXT NOT NULL
            )""")
    def verify(self,reference,body,actor):
        if not body.verified:
            raise BusinessError("Verifica el abono en los movimientos bancarios antes de confirmar")
        self.service.ident(reference)
        if len(reference)!=12: raise BusinessError("Referencia de pago inválida")
        bank=self.service.ident(body.bank_reference.strip().upper())
        member=self.service.ident(body.member_reference)
        if body.ends<body.starts or (body.ends-body.starts).days>730:
            raise BusinessError("Periodo inválido")
        start,end=body.starts.isoformat(),body.ends.isoformat()
        with self.service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            rows=c.execute("""SELECT p.*,d.plan,d.status AS draft_status FROM payment_requests p
                JOIN drafts d ON d.id=p.draft WHERE substr(p.id,1,12)=?""",(reference,)).fetchall()
            if len(rows)!=1: raise BusinessError("Pago no disponible o referencia ambigua")
            p=rows[0]
            if body.amount_minor!=p["amount_minor"]: raise BusinessError("El importe no coincide")
            m=c.execute("SELECT id FROM members WHERE reference=? AND active=1",(member,)).fetchone()
            if not m: raise BusinessError("Registra primero el socio")
            existing=c.execute("""SELECT s.*,m.member_id,m.starts,m.ends FROM manual_settlements s
                JOIN membership_periods m ON m.id=s.period_id WHERE s.payment_id=?""",(p["id"],)).fetchone()
            def response(period):
                return {"status":"manual_verified","period_id":period,"payment_confirmed":True,
                        "membership_active":body.starts<=today()<=body.ends,"access_authorized":False,
                        "verification":"manual"}
            if existing:
                if (existing["bank_reference"],existing["member_id"],existing["starts"],existing["ends"])!=(bank,m["id"],start,end):
                    raise BusinessError("Este pago ya fue registrado con otros datos")
                return response(existing["period_id"])
            if p["status"]!="not_connected" or p["draft_status"]!="draft":
                raise BusinessError("Solicitud no pendiente")
            if c.execute("SELECT 1 FROM manual_settlements WHERE bank_reference=?",(bank,)).fetchone():
                raise BusinessError("Referencia bancaria ya utilizada")
            if c.execute("SELECT 1 FROM membership_periods WHERE member_id=? AND starts<=? AND ends>=?",(m["id"],end,start)).fetchone():
                raise BusinessError("El periodo se superpone a una membresía existente")
            period=secrets.token_hex(16)
            stamp=now()
            c.execute("INSERT INTO membership_periods VALUES(?,?,?,?,?,?,?,?)",
                (period,m["id"],p["plan"],start,end,"PAY-"+period,actor,stamp))
            c.execute("INSERT INTO manual_settlements VALUES(?,?,?,?,?,?)",
                (p["id"],bank,period,p["amount_minor"],actor,stamp))
            c.execute("UPDATE payment_requests SET status='manual_verified' WHERE id=?",(p["id"],))
            c.execute("UPDATE drafts SET status='completed',updated=? WHERE id=?",(stamp,p["draft"]))
            return response(period)

def build_settlements_router(registry):
    router=APIRouter()
    @router.post("/admin/payments/{reference}/verify")
    def verify(reference:str,body:SettlementInput,x_admin_token:str=Header("")):
        try:
            p=registry.authenticate(x_admin_token,"fitness","admin")
            r=Settlements(registry.fitness_service(p)).verify(reference,body,p.credential_id)
            return JSONResponse(r,headers={"Cache-Control":"no-store"})
        except AuthorizationError:
            raise HTTPException(401,"No autorizado") from None
        except BusinessError as e:
            raise HTTPException(400,str(e)) from None
    return router
