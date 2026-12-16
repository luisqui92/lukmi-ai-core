"""Authenticated audio bridge for the Fitness pilot. Never logs audio or keys."""
import asyncio
import base64
import json
import logging
import os
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlencode
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import HTMLResponse, Response, JSONResponse
from fitness.tenancy import AuthorizationError
from fitness.live_tools import build_setup, execute_tool, CHANGO_ACCENT
from fitness.live_enrollment import LiveEnrollment
from fitness.chango_show import ShuffleBag,DYNAMICS,INVITATIONS

from fitness.live_pairing import Pairings, COOKIE, PATH, TTL
from pydantic import BaseModel, Field

class PairRequest(BaseModel):
    token: str = Field(min_length=43,max_length=43)

LOG = logging.getLogger("lukmi.live")
ORIGIN = "https://lukmi.chatgo.ia.bo"
ENDPOINT = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
MAX_SECONDS = 120
MAX_BYTES = 32000 * MAX_SECONDS
MAX_STARTS = 10

def config(registry,profile="fitness"):
    # Separate server-only key; never served by a web route.
    p = registry.root.parent / "live.key"
    if p.stat().st_mode & 0o077 or not p.is_file():
        raise ValueError("Permisos de clave inválidos")
    key = p.read_text().strip()
    if not key or len(key) > 256 or any(ch.isspace() for ch in key):
        raise ValueError("Clave inválida")
    model = os.environ.get("LUKMI_LIVE_MODEL", "gemini-3.1-flash-live-preview")
    return ENDPOINT+"?"+urlencode({"key":key}), build_setup(model,profile)

class Budget:
    def __init__(self, max_starts=MAX_STARTS):
        self.max_starts=max_starts
        self.active=False
        self.starts=deque()
    def acquire(self, now):
        while self.starts and self.starts[0] <= now-3600:
            self.starts.popleft()
        if self.active or len(self.starts)>=self.max_starts:
            return False
        self.active=True
        self.starts.append(now)
        return True
    def release(self):
        self.active=False

def valid_audio(data):
    return isinstance(data,bytes) and 0<len(data)<=12800 and len(data)%2==0

def chango_greeting(group=False,dynamic=None):
    choice=" Dinámica elegida para este turno: "+dynamic+" No repitas otra dinámica; si no le interesa, charla brevemente." if dynamic else ""
    if group:
        return "Hay varias personas participando. Saluda naturalmente: ¡Hola! ¿Cómo están? Soy Chan’Go. Invítalos a participar juntos; usa ustedes y plurales. No preguntes todos sus nombres, no menciones creadores salvo que pregunten."+choice
    return "Empieza naturalmente: ¡Hola! ¿Cómo estás? Soy Chan’Go. Pregunta cómo quiere que le llames. No menciones tus creadores ni el proyecto salvo que te pregunten."+choice

def fitness_greeting(group):
    return ("Da una bienvenida breve al grupo usando ustedes; ofrece ayuda con planes o ingreso." if group else "Da una bienvenida breve en singular y ofrece ayuda con planes o ingreso.")+" No afirmes reconocer identidades, registrar ingresos ni conocer membresías por la cámara."

async def relay(browser, gemini, registry, principal, profile="fitness", group=False, dynamic=None):
    chango=profile=="chango"
    closing=asyncio.Event()
    turn_boundary=asyncio.Event()
    farewell_done=asyncio.Event()
    enrollment=None if chango else LiveEnrollment(registry,principal)
    enrollment_lock=asyncio.Lock()
    async def event(kind, **extra):
        await browser.send_json({"type":kind,**extra})
    await event("ready")
    await gemini.send(json.dumps({"realtimeInput":{"text":chango_greeting(group,dynamic) if chango else fitness_greeting(group)}}))
    async def upload():
        nonlocal group
        last_audience=0.0
        audience_changes=0
        total=0
        started=time.monotonic()
        while True:
            message=await browser.receive()
            if message["type"]=="websocket.disconnect":
                return
            if message.get("text")=="stop":
                return
            if message.get("text") is not None:
                raw=message["text"]
                if len(raw)>256: raise ValueError("Mensaje inválido")
                command=json.loads(raw)
                if chango or isinstance(command,dict) and command.get("type")=="audience":
                    if not isinstance(command,dict) or set(command)!={"type","group"} or command["type"]!="audience" or type(command["group"]) is not bool:
                        raise ValueError("Comando no autorizado")
                    now=time.monotonic()
                    if closing.is_set() or command["group"]==group or audience_changes>=8 or now-last_audience<4:
                        continue
                    group=command["group"]
                    last_audience=now
                    audience_changes+=1
                    context="Ahora participan varias personas: usa ustedes y plurales" if group else "Ahora participa una persona: usa el singular"
                    await gemini.send(json.dumps({"realtimeInput":{"text":context+(". Es un ajuste de contexto, no una pregunta. No saludes de nuevo ni inicies otro tema. Mantén la dinámica actual y permite responder; si estás esperando una respuesta, no reveles la solución." if chango else ". Ajuste de audiencia anónimo, no una pregunta. Continúa la atención sin reiniciar, sin repetir saludos ni afirmar identidades o asistencias. No interrumpas una inscripción pendiente.")}}))
                    continue
                if not isinstance(command,dict) or set(command)!={"type","nonce"} or command["type"] not in ("enroll_confirm","enroll_cancel") or not isinstance(command["nonce"],str):
                    raise ValueError("Mensaje inválido")
                async with enrollment_lock:
                    result=await asyncio.to_thread(enrollment.decide,command["nonce"],command["type"]=="enroll_confirm")
                    await event("enrollment_result",**result)
                    await gemini.send(json.dumps({"realtimeInput":{"text":"Resultado verificado del servidor: "+result["message"]+" Comunícalo brevemente, sin inventar."}}))
                continue
            audio=message.get("bytes")
            if not valid_audio(audio):
                raise ValueError("Trama inválida")
            total+=len(audio)
            if total>(32000*150 if chango else MAX_BYTES) or total>32000*(time.monotonic()-started+2):
                raise ValueError("Límite de audio")
            if closing.is_set():continue
            await gemini.send(json.dumps({"realtimeInput":{"audio":{"mimeType":"audio/pcm;rate=16000","data":base64.b64encode(audio).decode("ascii")}}}))
    async def download():
        count=0
        async for raw in gemini:
            data=json.loads(raw)
            calls=data.get("toolCall",{}).get("functionCalls",[])
            if calls:
                if chango:
                    results=[]
                    for fc in calls:
                        count+=1
                        if count>8:raise ValueError("Límite de herramientas")
                        name,args=fc.get("name"),fc.get("args",{})
                        if name=="gesto_chango" and isinstance(args,dict) and set(args)=={"gesture"} and args["gesture"] in ("joy","surprise","think"):
                            if not closing.is_set():await event("expression",gesture=args["gesture"])
                            results.append({"id":fc["id"],"name":name,"response":{"ok":True}})
                            continue
                        if name!="cerrar_turno_chango" or args!={}:raise ValueError("Herramienta no autorizada")
                        if not closing.is_set():
                            closing.set()
                            await event("closing")
                        results.append({"id":fc["id"],"name":fc["name"],"response":{"ok":True,"instruction":"Ahora pronuncia la respuesta de la adivinanza si falta, celebra y despídete brevemente. No hagas otra pregunta."}})
                    await gemini.send(json.dumps({"toolResponse":{"functionResponses":results}}))
                    continue
                results=[]
                for fc in calls:
                    count+=1
                    if count>20:
                        raise ValueError("Límite de herramientas")
                    if fc.get("name")=="preparar_inscripcion":
                        async with enrollment_lock:
                            result,proposal=await asyncio.to_thread(enrollment.prepare,fc.get("args",{}))
                            if proposal: await event("enrollment_proposal",**proposal)
                    else:
                        result=await asyncio.to_thread(execute_tool,registry,principal,fc.get("name"),fc.get("args",{}))
                    results.append({"id":fc["id"],"name":fc["name"],"response":result})
                await gemini.send(json.dumps({"toolResponse":{"functionResponses":results}}))
            if data.get("goAway"):
                await event("finish")
                return
            content=data.get("serverContent",{})
            if content.get("interrupted"):
                await event("interrupt")
                continue
            for part in content.get("modelTurn",{}).get("parts",[]):
                inline=part.get("inlineData",{})
                mime=inline.get("mimeType","")
                if mime.startswith("audio/pcm"):
                    if "rate=" in mime and "rate=24000" not in mime:
                        raise ValueError("Frecuencia no compatible")
                    audio=base64.b64decode(inline["data"],validate=True)
                    if len(audio)>512000 or len(audio)%2:
                        raise ValueError("Audio de salida inválido")
                    await browser.send_bytes(audio)
            if content.get("turnComplete"):
                turn_boundary.set()
                await event("turn")
                if chango and closing.is_set():
                    farewell_done.set()
    async def authorization():
        while True:
            await asyncio.sleep(5)
            await asyncio.to_thread(registry.fitness_service,principal)
    async def farewell():
        try:
            await asyncio.wait_for(farewell_done.wait(),timeout=100)
        except TimeoutError:
            if not closing.is_set():
                turn_boundary.clear()
                try: await asyncio.wait_for(turn_boundary.wait(),timeout=8)
                except TimeoutError: pass
                if not closing.is_set():
                    closing.set()
                    await event("closing")
                    await gemini.send(json.dumps({"realtimeInput":{"text":"Debemos dar paso a otra persona. Si hay una adivinanza pendiente, di su solución de forma amable. Agradece y despídete, sin iniciar otra pregunta."}}))
            try: await asyncio.wait_for(farewell_done.wait(),timeout=25)
            except TimeoutError: pass
        await event("finish")
        await asyncio.sleep(15)
    tasks=[asyncio.create_task(f()) for f in ((upload,download,authorization,farewell) if chango else (upload,download,authorization))]
    try:
        done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)

def build_live_router(registry):
    router=APIRouter()
    budget=Budget()
    chango_budget=Budget(40)
    invitation_budget=Budget(16)
    dynamics=ShuffleBag(DYNAMICS)
    invitations=ShuffleBag(INVITATIONS)
    invitation_cache={}
    invitation_lock=asyncio.Lock()
    pairings=Pairings(registry)
    from fitness.chango_stage import build_stage_router
    router.include_router(build_stage_router(pairings))
    def check_origin(request):
        if request.headers.get("origin")!=ORIGIN:
            raise HTTPException(403,"Origen no autorizado")
    @router.get("/live/status")
    def status(request:Request):
        try:
            principal=pairings.resolve(request.cookies.get(COOKIE))
            from fitness.reception_info import get_info
            gym_name=get_info(registry.fitness_service(principal))["name"]
            active=True
        except AuthorizationError:
            active=False;gym_name=""
        return JSONResponse({"paired":active,**({"gym_name":gym_name} if gym_name else {})},headers={"Cache-Control":"no-store"})
    @router.post("/live/pair")
    def pair(body:PairRequest,request:Request):
        check_origin(request)
        try:
            value=pairings.create(body.token,request.cookies.get(COOKIE))
        except AuthorizationError:
            raise HTTPException(401,"Credencial no autorizada") from None
        response=JSONResponse({"paired":True},headers={"Cache-Control":"no-store"})
        response.set_cookie(COOKIE,value,max_age=TTL,secure=True,httponly=True,samesite="strict",path=PATH)
        return response
    @router.post("/live/activate")
    def activate(body:PairRequest,request:Request):
        check_origin(request)
        try:
            value=pairings.redeem_ticket(body.token,request.cookies.get(COOKIE))
        except AuthorizationError:
            raise HTTPException(401,"Enlace vencido o utilizado") from None
        response=JSONResponse({"paired":True},headers={"Cache-Control":"no-store"})
        response.set_cookie(COOKIE,value,max_age=TTL,secure=True,httponly=True,samesite="strict",path=PATH)
        return response
    @router.post("/live/unpair")
    def unpair(request:Request):
        check_origin(request)
        pairings.remove(request.cookies.get(COOKIE))
        response=JSONResponse({"paired":False},headers={"Cache-Control":"no-store"})
        response.delete_cookie(COOKIE,path=PATH,secure=True,httponly=True,samesite="strict")
        return response
    @router.get("/live/")
    def page(profile:str="fitness"):
        if profile not in ("fitness","chango"):raise HTTPException(404)
        html=Path(__file__).with_name("chango_live.html" if profile=="chango" else "live.html").read_text()
        return HTMLResponse(html,headers={"Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"})
    @router.get("/live/audio.js")
    def script():
        return Response(Path(__file__).with_name("live_audio.js").read_text(),media_type="application/javascript",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
    @router.get("/live/worklet.js")
    def worklet():
        return Response(Path(__file__).with_name("live_worklet.js").read_text(),media_type="application/javascript",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
    async def invite(browser):
        # Same Gemini voice. Cache only generic promotional audio, never visitor speech.
        phrase=invitations.take()
        async def prepare():
            async with invitation_lock:
                if phrase in invitation_cache:return invitation_cache[phrase]
                if not invitation_budget.acquire(time.monotonic()):raise ValueError("Límite de invitaciones")
                try:
                    url,setup=await asyncio.to_thread(config,registry,"chango")
                    setup["setup"].pop("tools",None)
                    setup["setup"]["systemInstruction"]={"parts":[{"text":CHANGO_ACCENT+"Eres Chan’Go. Pronuncia exactamente la frase indicada, sin añadir nada."}]}
                    from websockets.asyncio.client import connect
                    parts=[]
                    total=0
                    async with asyncio.timeout(22):
                        async with connect(url,open_timeout=8,close_timeout=2,max_size=2000000,max_queue=8) as gemini:
                            await gemini.send(json.dumps(setup))
                            first=json.loads(await asyncio.wait_for(gemini.recv(),timeout=10))
                            if "setupComplete" not in first:raise ValueError("Configuración rechazada")
                            await gemini.send(json.dumps({"realtimeInput":{"text":phrase}}))
                            async for raw in gemini:
                                data=json.loads(raw)
                                if data.get("goAway") or data.get("toolCall"):raise ValueError("Invitación no disponible")
                                content=data.get("serverContent",{})
                                for part in content.get("modelTurn",{}).get("parts",[]):
                                    inline=part.get("inlineData",{})
                                    mime=inline.get("mimeType","")
                                    if mime.startswith("audio/pcm"):
                                        if "rate=" in mime and "rate=24000" not in mime:raise ValueError("Audio inválido")
                                        pcm=base64.b64decode(inline["data"],validate=True)
                                        total+=len(pcm)
                                        if len(pcm)%2 or total>48000*10:raise ValueError("Invitación larga")
                                        parts.append(pcm)
                                if content.get("turnComplete"):break
                    if not parts:raise ValueError("Sin audio")
                    # At most 8 phrases × 10 seconds PCM in memory.
                    invitation_cache[phrase]=tuple(parts)
                    return invitation_cache[phrase]
                finally:invitation_budget.release()
        task=asyncio.create_task(prepare())
        disconnected=asyncio.create_task(browser.receive())
        try:
            done,_=await asyncio.wait((task,disconnected),return_when=asyncio.FIRST_COMPLETED)
            if disconnected in done:return
            parts=task.result()
            await browser.send_json({"type":"ready"})
            for pcm in parts:await browser.send_bytes(pcm)
            await browser.send_json({"type":"finish"})
        finally:
            for pending in (task,disconnected):pending.cancel()
            await asyncio.gather(task,disconnected,return_exceptions=True)

    @router.websocket("/live/ws")
    async def live(browser:WebSocket):
        if browser.headers.get("origin")!=ORIGIN:
            await browser.close(code=1008)
            return
        await browser.accept()
        acquired=False
        profile=browser.query_params.get("profile","fitness")
        selected_budget=chango_budget if profile=="chango" else budget
        try:
            if profile not in ("fitness","chango"):raise ValueError("Perfil inválido")
            if browser.cookies.get(COOKIE):
                principal=await asyncio.to_thread(pairings.resolve,browser.cookies[COOKIE])
            else:
                # Legacy authorized terminal/native clients remain supported.
                raw=await asyncio.wait_for(browser.receive_text(),timeout=5)
                if len(raw)>256: raise ValueError("Autenticación inválida")
                msg=json.loads(raw)
                if not isinstance(msg,dict) or set(msg)!={"token"}:
                    raise ValueError("Autenticación inválida")
                principal=await asyncio.to_thread(registry.authenticate,msg["token"],"fitness","device")
            if profile=="chango" and browser.query_params.get("mode")=="invite":
                await invite(browser)
                await browser.close()
                return
            url,setup=await asyncio.to_thread(config,registry,profile)
            acquired=selected_budget.acquire(time.monotonic())
            if not acquired:
                await browser.send_json({"type":"error","message":"Límite de sesiones del piloto."})
                await browser.close(code=1013)
                return
            from websockets.asyncio.client import connect
            async with asyncio.timeout(160 if profile=="chango" else MAX_SECONDS):
                async with connect(url,open_timeout=10,close_timeout=2,max_size=2000000,max_queue=8) as gemini:
                    await gemini.send(json.dumps(setup))
                    first=json.loads(await asyncio.wait_for(gemini.recv(),timeout=12))
                    if "setupComplete" not in first:
                        raise ValueError("Configuración rechazada")
                    await relay(browser,gemini,registry,principal,profile,group=browser.query_params.get("group")=="1",dynamic=dynamics.take() if profile=="chango" else None)
            await browser.close()
        except WebSocketDisconnect:
            pass
        except (AuthorizationError,ValueError,TypeError,KeyError):
            try: await browser.close(code=1008)
            except Exception: pass
        except TimeoutError:
            try:
                await browser.send_json({"type":"finish"})
                await browser.close()
            except Exception: pass
        except Exception as exc:
            # Never log exception messages: upstream URLs can contain credentials.
            LOG.warning("Live relay closed: %s",type(exc).__name__)
            try:
                await browser.send_json({"type":"error","message":"Conexión de voz no disponible."})
                await browser.close(code=1011)
            except Exception: pass
        finally:
            if acquired: selected_budget.release()
    from fitness.face_pilot import build_face_device_router
    router.include_router(build_face_device_router(registry))
    return router
