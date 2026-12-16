"""Tenant-aware commercial endpoints. Mount instead of the single-tenant pilot router."""
from fastapi import APIRouter, Depends, Header, HTTPException
from fitness.business import BusinessError
from fitness.routes import Plan, Benefit, Ref
from fitness.tenancy import AuthorizationError

def build_tenant_router(registry):
    router = APIRouter(prefix="/v1/fitness/business")

    def resolve(token, role):
        try:
            principal = registry.authenticate(token, "fitness", role)
            return registry.fitness_service(principal)
        except AuthorizationError:
            raise HTTPException(401, "No autorizado") from None

    def device(x_device_token: str = Header(default="")):
        return resolve(x_device_token, "device")

    def admin(x_admin_token: str = Header(default="")):
        return resolve(x_admin_token, "admin")

    def run(fn, *args):
        try:
            return fn(*args)
        except BusinessError as e:
            raise HTTPException(400, str(e)) from None

    @router.get("/plans")
    def plans(service=Depends(device)):
        return service.plans()

    @router.put("/admin/plans/{plan_id}")
    def save_plan(plan_id: str, p: Plan, service=Depends(admin)):
        run(service.save_plan, plan_id, p.name, p.amount_minor, p.active)
        return {"status": "saved"}

    @router.post("/drafts")
    def draft(p: Ref, service=Depends(device)):
        return run(service.create_draft, p.reference)

    @router.post("/drafts/{draft_id}/payment")
    def payment(draft_id: str, service=Depends(device)):
        return run(service.request_payment, draft_id)

    @router.get("/benefits")
    def benefits(service=Depends(device)):
        return service.benefits()

    @router.put("/admin/benefits/{benefit_id}")
    def save_benefit(benefit_id: str, p: Benefit, service=Depends(admin)):
        run(service.save_benefit, benefit_id, p.title, p.terms, p.active)
        return {"status": "saved"}

    @router.post("/admin/coupons")
    def coupon(p: Ref, service=Depends(admin)):
        return run(service.issue_coupon, p.reference)

    @router.post("/admin/redeem")
    def redeem(p: Ref, service=Depends(admin)):
        return run(service.redeem_coupon, p.reference)

    @router.post("/attendance")
    def attendance(p: Ref, service=Depends(device)):
        return run(service.request_attendance, p.reference)

    from fitness.enrollment import build_enrollment_router
    router.include_router(build_enrollment_router(registry))
    from fitness.live_gateway import build_live_router
    router.include_router(build_live_router(registry))
    from fitness.city_demo import build_city_router
    router.include_router(build_city_router(registry))
    return router
