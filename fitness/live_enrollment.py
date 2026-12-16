"""Prepare an enrollment by voice; only a direct kiosk confirmation may save it."""
import secrets
import time
from uuid import uuid4
from fitness.enrollment import Enrollment
from fitness.business import BusinessError
from fitness.tenancy import AuthorizationError
from fitness.bank_qr import read_qr
from fitness.enrollment import price

class LiveEnrollment:
    def __init__(self,registry,principal):
        self.registry=registry
        self.principal=principal
        self.session=str(uuid4())
        self.pending=None
        self.completed=None
    def prepare(self,args):
        if self.completed:
            return {"ok":False,"error":"Ya existe una solicitud en esta atención"},None
        if not isinstance(args,dict) or set(args)!={"plan_code"}:
            return {"ok":False,"error":"Selecciona un código de plan"},None
        try:
            code=args["plan_code"]
            service=self.registry.fitness_service(self.principal)
            service.ident(code)
            plan=next((p for p in service.plans() if p["id"]==code),None)
            if not plan:
                return {"ok":False,"error":"Plan no disponible"},None
            e=Enrollment(service)
            e.turn(self.principal.credential_id,self.session,"quiero inscribirme")
            r=e.turn(self.principal.credential_id,self.session,"plan "+code)
            if r.get("intent")!="enrollment_confirm":
                return {"ok":False,"error":"Plan no disponible"},None
            # Display the exact quote from the deterministic backend.
            quote=r["reply"].replace("¿Confirmas que prepare la solicitud? Di sí o no. ","")
            self.pending=(secrets.token_urlsafe(24),time.monotonic()+45)
            return {"ok":True,"status":"awaiting_touch","message":quote+" Para guardar, pulsa Confirmar solicitud en la pantalla."}, {"nonce":self.pending[0],"message":quote,"expires_seconds":45}
        except (AuthorizationError,BusinessError,TypeError):
            return {"ok":False,"error":"Operación no disponible"},None
    def decide(self,nonce,confirm):
        if self.completed and nonce==self.completed[0]:
            return self.completed[1]
        if not self.pending or nonce!=self.pending[0] or time.monotonic()>self.pending[1]:
            return {"ok":False,"message":"Solicitud vencida. Pide una nueva propuesta."}
        self.pending=None
        try:
            e=Enrollment(self.registry.fitness_service(self.principal))
            r=e.turn(self.principal.credential_id,self.session,"si confirmo" if confirm else "cancelar",prepare_payment=True)
            result={"ok":r.get("intent")=="enrollment_registered","message":r.get("reply","No se registró la solicitud."),"reference":r.get("reference"),"payment_confirmed":False,"membership_active":False}
            if result["ok"]:
                result.update(payment_status=r.get("payment_status","not_connected"),amount_minor=r.get("amount_minor"),qr=None)
                qr=read_qr(self.registry.fitness_service(self.principal),include_image=True)
                if qr["configured"]:
                    result["qr"]=qr["png"]
                    result["beneficiary"]=qr["beneficiary"]
                    result["message"]="Solicitud registrada. Referencia "+str(result["reference"])+". Importe: "+price(result["amount_minor"])+" bolivianos. El QR del gimnasio está en pantalla. Comprueba el beneficiario, introduce el importe indicado y muestra el comprobante a recepción. El pago y la membresía aún no están confirmados."
                self.completed=(nonce,result)
            return result
        except (AuthorizationError,BusinessError):
            return {"ok":False,"message":"No se pudo registrar la solicitud."}
