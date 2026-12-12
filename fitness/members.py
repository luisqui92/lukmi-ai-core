"""Administrative membership records, manually verified against the gym's source system.
No payment confirmation, biometric processing or automatic physical access.
"""
from datetime import date, datetime, timezone, timedelta
import secrets
from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from fitness.business import BusinessError
from fitness.tenancy import AuthorizationError

def today():
    return (datetime.now(timezone.utc)-timedelta(hours=4)).date()

class Members:
    def __init__(self, service):
        self.service=service
        with service.connection() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS members(
              id TEXT PRIMARY KEY, reference TEXT UNIQUE NOT NULL,
              name TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
              created TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS membership_periods(
              id TEXT PRIMARY KEY, member_id TEXT NOT NULL REFERENCES members(id),
              plan_id TEXT NOT NULL REFERENCES plans(id),
              starts TEXT NOT NULL, ends TEXT NOT NULL,
              external_reference TEXT UNIQUE NOT NULL,
              verified_by TEXT NOT NULL, created TEXT NOT NULL,
              CHECK(starts<=ends)
            );
            """)
    def register(self, reference, name):
        reference=self.service.ident(reference)
        name=self.service.clean(name,120)
        with self.service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM members WHERE reference=?",(reference,)).fetchone():
                raise BusinessError("La referencia del socio ya existe")
            key=secrets.token_hex(16)
            c.execute("INSERT INTO members VALUES(?,?,?,?,?)",(key,reference,name,1,datetime.now(timezone.utc).isoformat()))
            return {"id":key,"reference":reference,"name":name,"active":True}
    def record_period(self, member_id, plan_id, starts, ends, external_reference, actor):
        self.service.ident(member_id); self.service.ident(plan_id)
        external_reference=self.service.ident(external_reference)
        if not isinstance(starts,date) or not isinstance(ends,date) or ends<starts or (ends-starts).days>730:
            raise BusinessError("Periodo inválido")
        with self.service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT 1 FROM members WHERE id=? AND active=1",(member_id,)).fetchone():
                raise BusinessError("Socio no disponible")
            if not c.execute("SELECT 1 FROM plans WHERE id=? AND active=1",(plan_id,)).fetchone():
                raise BusinessError("Plan no disponible")
            existing=c.execute("SELECT * FROM membership_periods WHERE external_reference=?",(external_reference,)).fetchone()
            if existing:
                if (existing["member_id"],existing["plan_id"],existing["starts"],existing["ends"])!=(member_id,plan_id,starts.isoformat(),ends.isoformat()):
                    raise BusinessError("Referencia de verificación ya utilizada")
                return {"id":existing["id"],"payment_confirmed":False,"access_authorized":False}
            overlap=c.execute("SELECT 1 FROM membership_periods WHERE member_id=? AND starts<=? AND ends>=?",(member_id,ends.isoformat(),starts.isoformat())).fetchone()
            if overlap: raise BusinessError("La membresía se superpone a un periodo existente")
            key=secrets.token_hex(16)
            c.execute("INSERT INTO membership_periods VALUES(?,?,?,?,?,?,?,?)",(key,member_id,plan_id,starts.isoformat(),ends.isoformat(),external_reference,actor,datetime.now(timezone.utc).isoformat()))
            return {"id":key,"payment_confirmed":False,"access_authorized":False}
    def list_members(self, search="", offset=0):
        d=today().isoformat()
        with self.service.connection() as c:
            rows=c.execute("""
              SELECT m.id,m.reference,m.name,m.active,
                CASE WHEN m.active=0 THEN 'inactive'
                WHEN EXISTS(SELECT 1 FROM membership_periods p WHERE p.member_id=m.id AND p.starts<=? AND p.ends>=?) THEN 'valid'
                WHEN EXISTS(SELECT 1 FROM membership_periods p WHERE p.member_id=m.id AND p.starts>?) THEN 'scheduled'
                WHEN EXISTS(SELECT 1 FROM membership_periods p WHERE p.member_id=m.id) THEN 'expired'
                ELSE 'unverified' END AS membership_status,
                (SELECT max(ends) FROM membership_periods p WHERE p.member_id=m.id) AS last_end
              FROM members m WHERE instr(lower(m.name),lower(?))>0 OR instr(lower(m.reference),lower(?))>0
              ORDER BY m.name,m.id LIMIT 101 OFFSET ?
            """,(d,d,d,search,search,offset)).fetchall()
            return {"items":[dict(r) for r in rows[:100]],"has_more":len(rows)>100,"offset":offset}
    def history(self, member_id):
        self.service.ident(member_id)
        with self.service.connection() as c:
            if not c.execute("SELECT 1 FROM members WHERE id=?",(member_id,)).fetchone():
                raise BusinessError("Socio no disponible")
            return [dict(r) for r in c.execute("SELECT id,plan_id,starts,ends,external_reference,created FROM membership_periods WHERE member_id=? ORDER BY starts DESC LIMIT 100",(member_id,))]

class MemberInput(BaseModel):
    reference:str=Field(min_length=1,max_length=64)
    name:str=Field(min_length=1,max_length=120)

class PeriodInput(BaseModel):
    plan_id:str=Field(min_length=1,max_length=64)
    starts:date
    ends:date
    external_reference:str=Field(min_length=1,max_length=64)
    manually_verified:bool=False

def build_members_router(registry):
    router=APIRouter()
    def run(token, fn):
        try:
            p=registry.authenticate(token,"fitness","admin")
            svc=Members(registry.fitness_service(p))
            return JSONResponse(fn(svc,p),headers={"Cache-Control":"no-store"})
        except AuthorizationError:
            raise HTTPException(401,"No autorizado",headers={"Cache-Control":"no-store"}) from None
        except BusinessError as e:
            raise HTTPException(400,str(e),headers={"Cache-Control":"no-store"}) from None
    @router.get("/admin/members")
    def members(q:str=Query("",max_length=120),offset:int=Query(0,ge=0,le=100000),x_admin_token:str=Header("")):
        return run(x_admin_token,lambda s,p:s.list_members(q,offset))
    @router.post("/admin/members")
    def register(body:MemberInput,x_admin_token:str=Header("")):
        return run(x_admin_token,lambda s,p:s.register(body.reference,body.name))
    @router.get("/admin/members/{member_id}/periods")
    def periods(member_id:str,x_admin_token:str=Header("")):
        return run(x_admin_token,lambda s,p:s.history(member_id))
    @router.post("/admin/members/{member_id}/periods")
    def record(member_id:str,body:PeriodInput,x_admin_token:str=Header("")):
        def operation(s,p):
            if not body.manually_verified:
                raise BusinessError("Se requiere verificación administrativa externa")
            return s.record_period(member_id,body.plan_id,body.starts,body.ends,body.external_reference,p.credential_id)
        return run(x_admin_token,operation)
    return router
