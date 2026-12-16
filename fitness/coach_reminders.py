"""Scheduled, opt-in reminders. No send on import; disabled until explicit configuration."""
import argparse
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from fitness.meta_webhook import load_config, private_file
from fitness.tenancy import TenantRegistry
from fitness.whatsapp_coach import WhatsAppCoach
from fitness.delivery_status import message_ref
import logging
LOG=logging.getLogger("lukmi.meta.delivery")

INTRO="atletika_1"
DAILY="atletika2"
TEMPLATE_LANGUAGE="es_PE"
LOCAL=timezone(timedelta(hours=-4))

def approved_templates(cfg,token,waba,language):
    if not isinstance(waba,str) or not re.fullmatch(r"[0-9]{8,24}",waba):
        raise ValueError("Falta ID de cuenta de WhatsApp")
    result={}
    for name in (INTRO,DAILY):
        query=urlencode({"name":name,"fields":"name,status,language","limit":100})
        req=Request("https://graph.facebook.com/"+cfg["version"]+"/"+waba+"/message_templates?"+query,
                    headers={"Authorization":"Bearer "+token})
        with urlopen(req,timeout=10) as response:
            rows=json.loads(response.read(262144)).get("data",[])
        statuses={r.get("status") for r in rows if r.get("name")==name and r.get("language")==language}
        result[name]="APPROVED" if statuses=={"APPROVED"} else ",".join(sorted(str(s) for s in statuses)) or "NOT_FOUND"
    return result

def send_template(cfg,token,phone,name,language):
    body={"messaging_product":"whatsapp","recipient_type":"individual","to":phone,
          "type":"template","template":{"name":name,"language":{"code":language}}}
    req=Request("https://graph.facebook.com/"+cfg["version"]+"/"+cfg["phone_id"]+"/messages",
                data=json.dumps(body).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+token},method="POST")
    with urlopen(req,timeout=10) as response:
        result=json.loads(response.read(65536))
    if not result.get("messages"):raise ValueError("No aceptado")
    item=result["messages"][0]
    ref=message_ref(item.get("id"))
    status=item.get("message_status")
    result={"ref":ref,"provider_status":status if status in ("accepted","held_for_quality_assessment") else "unknown"}
    LOG.warning("WA_ACCEPTED %s",json.dumps(result,separators=(",",":")))
    return result

def run(service,config,send,*,at=None,apply=False,ignore_schedule=False):
    local=(at or datetime.now(timezone.utc)).astimezone(LOCAL)
    day=local.date().isoformat()
    minute=local.hour*60+local.minute
    mode=config.get("mode","pilot")
    if mode not in ("pilot","all"):raise ValueError("Modo inválido")
    if ignore_schedule and mode!="pilot":raise ValueError("Prueba inmediata solo en modo piloto")
    cap=config.get("max_daily",1)
    if type(cap) is not int or not 1<=cap<=100:raise ValueError("Límite inválido")
    language=config.get("language",TEMPLATE_LANGUAGE)
    if not re.fullmatch(r"[a-z]{2}(?:_[A-Z]{2})?",language):raise ValueError("Idioma inválido")
    WhatsAppCoach(service)
    with service.connection() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS coach_reminder_attempts(
            member_id TEXT NOT NULL REFERENCES members(id),day TEXT NOT NULL,
            template TEXT NOT NULL,status TEXT NOT NULL,created TEXT NOT NULL,
            PRIMARY KEY(member_id,day))""")
        rows=c.execute("""SELECT m.id,m.reference,l.sender,p.reminder_time,p.weekdays
            FROM members m JOIN coach_links l ON l.member_id=m.id
            JOIN coach_preferences p ON p.member_id=m.id
            WHERE m.active=1 AND p.enabled=1
            AND EXISTS(SELECT 1 FROM membership_periods v WHERE v.member_id=m.id AND v.starts<=? AND v.ends>=?)
            AND NOT EXISTS(SELECT 1 FROM coach_reminder_attempts a WHERE a.member_id=m.id AND a.day=?)
            ORDER BY p.reminder_time,m.id""",(day,day,day)).fetchall()
    counts={"eligible":0,"accepted":0,"uncertain":0,"skipped":0}
    for row in rows:
        if mode=="pilot" and row["reference"]!="DEMO001":continue
        if not ignore_schedule and str(local.isoweekday()) not in row["weekdays"].split(","):continue
        h,m=map(int,row["reminder_time"].split(":"))
        if not ignore_schedule and not 0<=minute-(h*60+m)<60:continue
        counts["eligible"]+=1
        if not apply or config.get("enabled") is not True:continue
        with service.connection() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT count(*) FROM coach_reminder_attempts WHERE day=?",(day,)).fetchone()[0]>=cap:
                counts["skipped"]+=1;continue
            active=c.execute("""SELECT 1 FROM coach_preferences p JOIN coach_links l ON l.member_id=p.member_id
                JOIN members m ON m.id=p.member_id WHERE p.member_id=? AND p.enabled=1 AND m.active=1 AND l.sender=?
                AND EXISTS(SELECT 1 FROM membership_periods v WHERE v.member_id=m.id AND v.starts<=? AND v.ends>=?)""",
                (row["id"],row["sender"],day,day)).fetchone()
            if not active:continue
            introduced=c.execute("SELECT 1 FROM coach_reminder_attempts WHERE member_id=? AND template=? AND status='accepted'",(row["id"],INTRO)).fetchone()
            template=DAILY if introduced else INTRO
            if not c.execute("INSERT OR IGNORE INTO coach_reminder_attempts VALUES(?,?,?,?,?)",
                (row["id"],day,template,"reserved",local.isoformat())).rowcount:continue
        # An uncertain send is not automatically retried: prevent duplicate outreach.
        try:
            send(row["sender"],template,language)
            status="accepted"
        except Exception:status="uncertain"
        with service.connection() as c:
            c.execute("UPDATE coach_reminder_attempts SET status=? WHERE member_id=? AND day=?",(status,row["id"],day))
        counts[status]+=1
    return counts

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--status",action="store_true")
    args=parser.parse_args()
    root=Path("/opt/lukmi-ai/data")
    config=json.loads(private_file(root/"coach-reminders.json"))
    registry=TenantRegistry(root/"commercial")
    cfg=load_config(registry.root)
    if cfg.get("dedicated_fitness") is not True:raise SystemExit("Número no dedicado")
    principal=registry.authenticate(cfg["device_token"],"fitness","device")
    service=registry.fitness_service(principal)
    token=private_file(root/"meta.key")
    if args.status or (args.apply and config.get("enabled") is True):
        statuses=approved_templates(cfg,token,config.get("waba_id"),config.get("language",TEMPLATE_LANGUAGE))
        print(json.dumps({"templates":statuses},ensure_ascii=False))
        if args.status:return
        if any(s!="APPROVED" for s in statuses.values()):
            print("Envío bloqueado: plantillas no aprobadas")
            return
    counts=run(service,config,lambda phone,name,lang:send_template(cfg,token,phone,name,lang),apply=args.apply)
    print(json.dumps(counts))
if __name__=="__main__":main()
