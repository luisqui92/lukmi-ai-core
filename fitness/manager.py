"""Fitness Manager pilot. The HTML shell is public; all business data is scoped to admin credentials."""
from pathlib import Path
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fitness.tenancy import AuthorizationError
from fitness.reception_info import ReceptionInfo,get_info,save_info
from fitness.bank_qr import BankQR,read_qr,save_qr
from fitness.business import BusinessError
from fitness.manager_dossier import dossier,report

NO_CACHE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
def build_manager_router(registry):
    router = APIRouter(prefix="/v1/fitness/business")
    @router.get("/manager/", include_in_schema=False)
    def manager():
        import secrets
        nonce = secrets.token_urlsafe(24)
        html = Path(__file__).with_name("manager.html").read_text(encoding="utf-8").replace("__NONCE__", nonce)
        return HTMLResponse(html, headers=NO_CACHE | {
            "Content-Security-Policy": "default-src 'none'; script-src 'nonce-"+nonce+"'; style-src 'nonce-"+nonce+"'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            "Referrer-Policy": "no-referrer",
        })

    @router.put("/admin/bank-qr")
    def update_bank_qr(body:BankQR,x_admin_token:str=Header(default="")):
        try:
            principal=registry.authenticate(x_admin_token,"fitness","admin")
            return JSONResponse(save_qr(registry.fitness_service(principal),body),headers=NO_CACHE)
        except AuthorizationError:
            raise HTTPException(401,"No autorizado",headers=NO_CACHE) from None
        except BusinessError as e:
            raise HTTPException(400,str(e),headers=NO_CACHE) from None
    @router.put("/admin/reception-info")
    def update_info(body:ReceptionInfo,x_admin_token:str=Header(default="")):
        try:
            principal=registry.authenticate(x_admin_token,"fitness","admin")
            service=registry.fitness_service(principal)
        except AuthorizationError:
            raise HTTPException(401,"No autorizado",headers=NO_CACHE) from None
        return JSONResponse(save_info(service,body),headers=NO_CACHE)
    @router.get("/admin/members/{member_id}/dossier")
    def member_dossier(member_id:str,x_admin_token:str=Header(default="")):
        try:
            p=registry.authenticate(x_admin_token,"fitness","admin")
            return JSONResponse(dossier(registry.fitness_service(p),member_id),headers=NO_CACHE)
        except AuthorizationError:
            raise HTTPException(401,"No autorizado",headers=NO_CACHE) from None
        except BusinessError:
            raise HTTPException(404,"Socio no disponible",headers=NO_CACHE) from None
    @router.get("/admin/reports")
    def reports(x_admin_token:str=Header(default="")):
        try:
            p=registry.authenticate(x_admin_token,"fitness","admin")
            return JSONResponse(report(registry.fitness_service(p)),headers=NO_CACHE)
        except AuthorizationError:
            raise HTTPException(401,"No autorizado",headers=NO_CACHE) from None
    @router.get("/admin/overview")
    def overview(x_admin_token: str = Header(default="")):
        try:
            principal = registry.authenticate(x_admin_token, "fitness", "admin")
            service = registry.fitness_service(principal)
        except AuthorizationError:
            raise HTTPException(401, "No autorizado", headers=NO_CACHE) from None
        with service.connection() as c:
            c.execute("BEGIN")
            counts = {key: c.execute(sql).fetchone()[0] for key,sql in {
                "plans": "SELECT count(*) FROM plans WHERE active=1",
                "drafts": "SELECT count(*) FROM drafts WHERE status='draft'",
                "payments": "SELECT count(*) FROM payment_requests WHERE status='not_connected'",
                "attendance": "SELECT count(*) FROM attendance_requests WHERE status='pending_verification'",
                "benefits": "SELECT count(*) FROM benefits WHERE active=1",
                "coupons": "SELECT count(*) FROM coupons WHERE redeemed IS NOT NULL",
            }.items()}
            result = {"counts":counts}
            for key,sql in {
                "plans": "SELECT id,name,amount_minor,active FROM plans ORDER BY name LIMIT 100",
                "benefits": "SELECT id,title,terms,active FROM benefits ORDER BY title LIMIT 100",
                "drafts": "SELECT substr(id,1,12) AS reference,plan,amount_minor,status,created FROM drafts ORDER BY created DESC LIMIT 100",
                "payments": "SELECT substr(p.id,1,12) AS reference,substr(p.draft,1,12) AS draft_reference,p.amount_minor,p.status,p.created FROM payment_requests p ORDER BY p.created DESC LIMIT 100",
                "attendance": "SELECT id,reference,status,created FROM attendance_requests ORDER BY created DESC LIMIT 100",
            }.items():
                result[key] = [dict(r) for r in c.execute(sql)]
        result["reception_info"]=get_info(service)
        result["bank_qr"]=read_qr(service)
        return JSONResponse(result, headers=NO_CACHE)
    from fitness.members import build_members_router
    router.include_router(build_members_router(registry))
    from fitness.settlements import build_settlements_router
    router.include_router(build_settlements_router(registry))
    from fitness.coach import build_coach_router
    router.include_router(build_coach_router(registry))
    from fitness.whatsapp_coach import build_whatsapp_coach_router
    router.include_router(build_whatsapp_coach_router(registry))
    from fitness.meta_webhook import build_meta_router
    router.include_router(build_meta_router(registry))
    from fitness.manager_sessions import build_session_router
    router.include_router(build_session_router(registry))
    from fitness.face_pilot import build_face_admin_router
    router.include_router(build_face_admin_router(registry))
    from fitness.manager_devices import build_device_admin_router
    router.include_router(build_device_admin_router(registry))
    return router
