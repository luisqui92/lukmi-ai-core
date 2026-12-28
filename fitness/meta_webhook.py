"""Direct Meta Cloud API pilot: verified inbound, explicit GYM routing, text replies only."""
import asyncio
import hashlib
import hmac
import json
import logging
import re
import time
from pathlib import Path
from urllib.request import Request as URLRequest, urlopen
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError
from fitness.whatsapp_coach import WhatsAppCoach, RelayInput
from fitness.tenancy import AuthorizationError
from fitness.coach_ai import enhance
from fitness.coach_presentation import present
from fitness.delivery_status import delivery_statuses
from fitness.reply_outbox import ReplyOutbox

LOG=logging.getLogger("lukmi.meta.delivery")

def private_file(path):
    p=Path(path)
    if not p.is_file() or p.stat().st_mode & 0o077:
        raise ValueError("Archivo privado no disponible")
    return p.read_text().strip()

def load_config(root):
    data=root.parent
    cfg=json.loads(private_file(data/"meta-webhook.json"))
    if not re.fullmatch(r"[0-9]{8,24}",cfg["phone_id"]):raise ValueError("Número inválido")
    if not re.fullmatch(r"v[0-9]{1,3}\.0",cfg["version"]):raise ValueError("Versión inválida")
    if len(cfg["app_secret"])<20 or len(cfg["verify_token"])<32:raise ValueError("Configuración inválida")
    return cfg

def valid_signature(secret,raw,signature):
    expected="sha256="+hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected,signature)

def messages(payload,phone_id,*,dedicated=False):
    if not isinstance(payload,dict) or payload.get("object")!="whatsapp_business_account":return
    for entry in payload.get("entry",[])[:50]:
        if not isinstance(entry,dict):continue
        for change in entry.get("changes",[])[:50]:
            if not isinstance(change,dict) or change.get("field")!="messages":continue
            v=change.get("value",{})
            if not isinstance(v,dict) or v.get("metadata",{}).get("phone_number_id")!=phone_id:continue
            for msg in v.get("messages",[])[:50]:
                if not isinstance(msg,dict) or msg.get("type")!="text":continue
                try:
                    body=RelayInput(sender=msg["from"],message_id=msg["id"],timestamp=int(msg["timestamp"]),text=msg["text"]["body"])
                except (KeyError,TypeError,ValueError,ValidationError):
                    continue
                if dedicated or re.match(r"(?i)^GYM(?:\s|$)",body.text.strip()):
                    yield body

def send_text(cfg,token,sender,reply):
    url="https://graph.facebook.com/"+cfg["version"]+"/"+cfg["phone_id"]+"/messages"
    body=json.dumps({"messaging_product":"whatsapp","recipient_type":"individual","to":sender,
        "type":"text","text":{"preview_url":False,"body":reply}}).encode()
    request=URLRequest(url,data=body,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},method="POST")
    with urlopen(request,timeout=8) as response:
        result=json.loads(response.read(65536))
        if not result.get("messages"):raise ValueError("Respuesta no aceptada")

def build_meta_router(registry):
    router=APIRouter()
    lock=asyncio.Lock()
    def config():
        try:return load_config(registry.root)
        except (OSError,ValueError,KeyError,TypeError):
            raise HTTPException(503,"Webhook sin configurar") from None
    @router.get("/coach/webhook")
    async def verify(request:Request):
        cfg=config();q=request.query_params
        if q.get("hub.mode")!="subscribe" or not hmac.compare_digest(q.get("hub.verify_token",""),cfg["verify_token"]):
            raise HTTPException(403,"Verificación inválida")
        return PlainTextResponse(q.get("hub.challenge","")[:256])
    @router.post("/coach/webhook")
    async def receive(request:Request):
        cfg=config()
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>262144:raise HTTPException(413,"Carga excesiva")
        if not valid_signature(cfg["app_secret"],raw,request.headers.get("x-hub-signature-256","")):
            raise HTTPException(403,"Firma inválida")
        try:payload=json.loads(raw)
        except (ValueError,TypeError):raise HTTPException(400,"JSON inválido") from None
        for status in delivery_statuses(payload,cfg["phone_id"]):
            LOG.warning("WA_DELIVERY %s",json.dumps(status,separators=(",",":")))
        async with lock:
            def process():
                try:
                    principal=registry.authenticate(cfg["device_token"],"fitness","device")
                    svc=WhatsAppCoach(registry.fitness_service(principal))
                    token=private_file(registry.root.parent/"meta.key")
                    dedicated=cfg.get("dedicated_fitness") is True
                    outbox=ReplyOutbox(svc.service)
                    failed=False
                    for msg in messages(payload,cfg["phone_id"],dedicated=dedicated):
                        # One failure must not block other messages; the 502 makes Meta retry.
                        try:
                            reply=outbox.pending(msg.message_id)
                            if not reply:
                                result=svc.receive(msg,dedicated=dedicated)
                                if not result.get("reply"):continue
                                outbox.save(msg.message_id,result["reply"])
                                reply=enhance(svc.service,registry.root.parent,msg,result,dedicated=dedicated)
                                reply=present(svc.service,msg.sender,msg.text,reply,dedicated=dedicated)
                                outbox.save(msg.message_id,reply)
                            outbox.deliver(msg.message_id,reply,lambda text:send_text(cfg,token,msg.sender,text))
                        except Exception as exc:
                            failed=True
                            LOG.warning("WA_REPLY_FAILED %s",type(exc).__name__)
                    if failed:raise HTTPException(502,"No se completó el procesamiento")
                except HTTPException:raise
                except AuthorizationError:raise HTTPException(503,"Vinculación no disponible") from None
                except Exception:raise HTTPException(502,"No se completó el procesamiento") from None
            await asyncio.to_thread(process)
        return {"ok":True}
    return router

def configure():
    import getpass,os,secrets
    root=Path("/opt/lukmi-ai/data")
    from fitness.tenancy import TenantRegistry
    registry=TenantRegistry(root/"commercial")
    admin=json.loads(private_file(registry.root/"fitness-pilot.json"))["admin_token"]
    p=registry.authenticate(admin,"fitness","admin")
    secret=getpass.getpass("App Secret de Meta (no se muestra): ").strip()
    if len(secret)<20 or not re.fullmatch(r"[A-Za-z0-9_-]+",secret):raise SystemExit("App Secret inválido")
    private_file(root/"meta.key")
    _,device=registry.issue(p.tenant_id,"device")
    cfg={"app_secret":secret,"verify_token":secrets.token_urlsafe(32),"device_token":device,"phone_id":"1310617335465972","version":"v27.0"}
    os.umask(0o077)
    tmp=root/"meta-webhook.tmp"
    tmp.write_text(json.dumps(cfg));tmp.chmod(0o600);tmp.replace(root/"meta-webhook.json")
    print("URL: https://lukmi.chatgo.ia.bo/lukmi-ai/v1/fitness/business/coach/webhook")
    print("Token de verificación: "+cfg["verify_token"])
if __name__=="__main__":configure()
