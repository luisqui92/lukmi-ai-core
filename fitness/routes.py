"""Mount under the existing LUKMI API, using its real auth dependencies."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictInt
from fitness.business import BusinessError

class Plan(BaseModel):
    name: str = Field(min_length=1,max_length=100)
    amount_minor: StrictInt = Field(gt=0,le=100000000)
    active: bool=True
class Benefit(BaseModel):
    title: str = Field(min_length=1,max_length=100)
    terms: str = Field(min_length=1,max_length=500)
    active: bool=True
class Ref(BaseModel):
    reference: str = Field(min_length=1,max_length=64)

def build_router(service, device_auth, admin_auth):
    router=APIRouter(prefix='/v1/fitness/business')
    def run(fn,*args):
        try: return fn(*args)
        except BusinessError as e: raise HTTPException(400,str(e)) from None
    @router.get('/plans',dependencies=[Depends(device_auth)])
    def plans(): return service.plans()
    @router.put('/admin/plans/{plan_id}',dependencies=[Depends(admin_auth)])
    def plan(plan_id:str,p:Plan):
        run(service.save_plan,plan_id,p.name,p.amount_minor,p.active); return {'status':'saved'}
    @router.post('/drafts',dependencies=[Depends(device_auth)])
    def draft(p:Ref): return run(service.create_draft,p.reference)
    @router.post('/drafts/{draft_id}/payment',dependencies=[Depends(device_auth)])
    def payment(draft_id:str): return run(service.request_payment,draft_id)
    @router.get('/benefits',dependencies=[Depends(device_auth)])
    def benefits(): return service.benefits()
    @router.put('/admin/benefits/{benefit_id}',dependencies=[Depends(admin_auth)])
    def benefit(benefit_id:str,p:Benefit):
        run(service.save_benefit,benefit_id,p.title,p.terms,p.active); return {'status':'saved'}
    @router.post('/admin/coupons',dependencies=[Depends(admin_auth)])
    def coupon(p:Ref): return run(service.issue_coupon,p.reference)
    @router.post('/admin/redeem',dependencies=[Depends(admin_auth)])
    def redeem(p:Ref): return run(service.redeem_coupon,p.reference)
    @router.post('/attendance',dependencies=[Depends(device_auth)])
    def attendance(p:Ref): return run(service.request_attendance,p.reference)
    return router
