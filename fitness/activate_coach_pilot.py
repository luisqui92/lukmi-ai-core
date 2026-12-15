"""Configure approved WhatsApp templates and test one authorized demo member.
Secrets are read locally, never printed. No bulk outreach.
"""
import argparse
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from fitness.meta_webhook import load_config,private_file
from fitness.tenancy import TenantRegistry
from fitness.whatsapp_coach import WhatsAppCoach
from fitness.coach import Coach,CoachInput
from fitness.coach_reminders import INTRO,DAILY,approved_templates,send_template,run
from fitness.members import today

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--business",required=True)
    parser.add_argument("--phone",required=True)
    parser.add_argument("--waba")
    args=parser.parse_args()
    for value in (args.business,args.phone,args.waba or args.business):
        if not re.fullmatch(r"[0-9]{8,24}",value):raise SystemExit("Identificador inválido")
    root=Path("/opt/lukmi-ai/data")
    registry=TenantRegistry(root/"commercial")
    cfg=load_config(registry.root)
    if cfg.get("dedicated_fitness") is not True:raise SystemExit("Número no dedicado a Fitness")
    token=private_file(root/"meta.key")
    base="https://graph.facebook.com/"+cfg["version"]+"/"
    def graph(path,**params):
        req=Request(base+path+"?"+urlencode(params),headers={"Authorization":"Bearer "+token})
        try:
            with urlopen(req,timeout=15) as r:return json.loads(r.read(524288))
        except HTTPError as e:
            try:
                err=json.loads(e.read(65536)).get("error",{})
                print("Meta:",path.split("/")[-1],"HTTP",e.code,"code",err.get("code"),"subcode",err.get("error_subcode"))
            except Exception:print("Meta HTTP",e.code)
            return {}
    candidates=set()
    if args.waba:candidates.add(args.waba)
    else:
        for edge in ("owned_whatsapp_business_accounts","client_whatsapp_business_accounts"):
            data=graph(args.business+"/"+edge,fields="id",limit=100)
            candidates.update(x["id"] for x in data.get("data",[]) if isinstance(x.get("id"),str))
        phone=graph(cfg["phone_id"],fields="whatsapp_business_account")
        linked=phone.get("whatsapp_business_account",{})
        if isinstance(linked,dict) and linked.get("id"):candidates.add(str(linked["id"]))
    matches=[]
    for waba in sorted(candidates):
        phones=graph(waba+"/phone_numbers",fields="id",limit=100).get("data",[])
        if not any(str(p.get("id"))==cfg["phone_id"] for p in phones):continue
        rows=graph(waba+"/message_templates",fields="name,status,language",limit=100).get("data",[])
        languages=[{x["language"] for x in rows if x.get("name")==name and x.get("status")=="APPROVED" and isinstance(x.get("language"),str)} for name in (INTRO,DAILY)]
        common=languages[0]&languages[1]
        if len(common)==1:matches.append((waba,next(iter(common))))
        elif "es" in common:matches.append((waba,"es"))
    if len(matches)!=1:raise SystemExit("No se pudo identificar una cuenta con las dos plantillas aprobadas. Revisa WABA/permisos/idioma.")
    waba,language=matches[0]
    statuses=approved_templates(cfg,token,waba,language)
    print(json.dumps({"templates":statuses,"language":language},ensure_ascii=False))
    if any(x!="APPROVED" for x in statuses.values()):raise SystemExit("Plantillas no aprobadas")
    p=registry.authenticate(cfg["device_token"],"fitness","device")
    s=registry.fitness_service(p)
    WhatsAppCoach(s)
    day=today().isoformat()
    with s.connection() as c:
        row=c.execute("""SELECT m.id,l.sender FROM members m JOIN coach_links l ON l.member_id=m.id
          WHERE m.reference='DEMO001' AND m.active=1 AND EXISTS(SELECT 1 FROM membership_periods v
          WHERE v.member_id=m.id AND v.starts<=? AND v.ends>=?)""",(day,day)).fetchone()
        total=c.execute("SELECT count(*) FROM members WHERE active=1 AND reference!='DEMO001'").fetchone()[0]
        eligible=c.execute("""SELECT count(*) FROM members m JOIN coach_links l ON l.member_id=m.id
          JOIN coach_preferences p ON p.member_id=m.id WHERE m.active=1 AND m.reference!='DEMO001' AND p.enabled=1
          AND EXISTS(SELECT 1 FROM membership_periods v WHERE v.member_id=m.id AND v.starts<=? AND v.ends>=?)""",(day,day)).fetchone()[0]
    print(json.dumps({"socios_reales_activos":total,"socios_reales_autorizados_vigentes_con_whatsapp":eligible}))
    if not row or row["sender"]!=args.phone:raise SystemExit("DEMO001 no coincide con el teléfono autorizado o membresía vencida")
    configpath=root/"coach-reminders.json"
    if configpath.exists():
        previous=json.loads(private_file(configpath))
        if previous.get("enabled") is True and previous.get("mode")=="all":raise SystemExit("Ya existe modo general activo; no se modifica")
    Coach(s).configure("DEMO001",CoachInput(enabled=True,consent_confirmed=True,reminder_time="08:00",weekdays=list(range(1,8))),"demo-owner-authorized-test")
    config={"enabled":True,"mode":"pilot","max_daily":1,"language":language,"waba_id":waba}
    def send(phone,name,lang):
        if phone!=args.phone:raise ValueError("Destinatario no autorizado")
        try:send_template(cfg,token,phone,name,lang)
        except HTTPError as e:
            try:
                err=json.loads(e.read(65536)).get("error",{})
                print("Envío Meta:",e.code,"code",err.get("code"),"subcode",err.get("error_subcode"))
            except Exception:print("Envío Meta HTTP",e.code)
            raise
    counts=run(s,config,send,apply=True,ignore_schedule=True)
    print(json.dumps({"prueba":counts}))
    if counts["uncertain"]:raise SystemExit("Envío incierto; no repetir automáticamente")
    if counts["accepted"]!=1:
        with s.connection() as c:
            existing=c.execute("SELECT status FROM coach_reminder_attempts WHERE member_id=? AND day=?",(row["id"],day)).fetchone()
        if not existing or existing["status"]!="accepted":raise SystemExit("No hay prueba aceptada hoy")
        print("Ya hubo un envío aceptado hoy; no se duplica.")
    os.umask(0o077)
    tmp=configpath.with_suffix(".tmp")
    with tmp.open("w") as out:json.dump(config,out)
    os.chmod(tmp,0o600);os.replace(tmp,configpath)
    print("PILOTO CONFIGURADO — 08:00 Bolivia")
if __name__=="__main__":main()
