"""Public visual-only stage. No audio, transcripts, names, camera frames or member data."""
import time
from pathlib import Path
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import HTMLResponse,Response,JSONResponse
from pydantic import BaseModel,Field
from typing import Literal
from fitness.live_pairing import COOKIE
from fitness.tenancy import AuthorizationError
HEADERS={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
class LipFrame(BaseModel):
    t:int=Field(ge=0,le=9999999999999)
    a:float=Field(ge=0,le=1,allow_inf_nan=False)
    r:float=Field(ge=0,le=1,allow_inf_nan=False)

class Visual(BaseModel):
    mode:Literal["idle","listening","speaking"]
    energy:float=Field(ge=0,le=1,allow_inf_nan=False)
    look:float=Field(default=0,ge=-1,le=1,allow_inf_nan=False)
    gesture:Literal["none","joy","surprise","think"]="none"
    frames:list[LipFrame]=Field(default_factory=list,max_length=60)
def build_stage_router(pairings):
    router=APIRouter()
    latest={"mode":"idle","energy":0.0,"look":0.0,"frames":[]}
    updated=0.0
    @router.get("/live/chango-stage")
    def read():
        snapshot=latest.copy() if time.monotonic()-updated<3 else {"mode":"idle","energy":0.0,"look":0.0,"frames":[]}
        snapshot["server_ms"]=int(time.time()*1000)
        return JSONResponse(snapshot,headers=HEADERS)
    @router.post("/live/chango-stage")
    def write(body:Visual,request:Request):
        nonlocal updated
        if request.headers.get("origin")!="https://lukmi.chatgo.ia.bo":raise HTTPException(403)
        try:pairings.resolve(request.cookies.get(COOKIE))
        except AuthorizationError:raise HTTPException(401) from None
        now=int(time.time()*1000)
        frames=sorted((x.model_dump() for x in body.frames if now-500<=x.t<=now+2000),key=lambda x:x["t"]) if body.mode=="speaking" else []
        latest.update(mode=body.mode,energy=body.energy if body.mode=="speaking" else 0.0,look=body.look,frames=frames,gesture=body.gesture)
        updated=time.monotonic()
        return JSONResponse({"ok":True,"server_ms":now},headers=HEADERS)
    @router.get("/live/chango-screen/")
    def screen():
        return HTMLResponse(Path(__file__).with_name("chango_screen.html").read_text(),headers=HEADERS|{
            "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            "Referrer-Policy":"no-referrer"})
    @router.get("/live/chango-visual.js")
    def visual():
        return Response(Path(__file__).with_name("chango_visual.js").read_text(),media_type="application/javascript",headers=HEADERS)
    return router
