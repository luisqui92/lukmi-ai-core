"""Explicit one-recipient template test: bounded five- or three-minute cadence.
No bulk sending, no daily timer changes, no automatic retry.
"""
import argparse
import fcntl
import json
import os
import re
import time
from datetime import datetime,timezone
from pathlib import Path
from urllib.error import HTTPError
from fitness.meta_webhook import load_config,private_file
from fitness.tenancy import TenantRegistry
from fitness.whatsapp_coach import WhatsAppCoach
from fitness.members import today
from fitness.coach_reminders import INTRO,DAILY,TEMPLATE_LANGUAGE,send_template

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--phone",required=True)
    p.add_argument("--language",default=TEMPLATE_LANGUAGE)
    p.add_argument("--three-minute-test",action="store_true",help="Seven sends at minutes 0,3,6,9,12,15,18 in a 20-minute window")
    p.add_argument("--retry-template-rejected",action="store_true",help="One explicit retry only after a definite first-send 132001 rejection")
    args=p.parse_args()
    if args.retry_template_rejected and not args.three_minute_test:raise SystemExit("Reintento permitido solo para prueba de 20 minutos")
    count,interval,window=(7,180,1200) if args.three_minute_test else (6,300,1800)
    if not re.fullmatch(r"591[67][0-9]{7}",args.phone) or not re.fullmatch(r"[a-z]{2}(?:_[A-Z]{2})?",args.language):
        raise SystemExit("Teléfono o idioma inválido")
    root=Path("/opt/lukmi-ai/data")
    registry=TenantRegistry(root/"commercial")
    cfg=load_config(registry.root)
    if cfg.get("dedicated_fitness") is not True:raise SystemExit("Número no dedicado a Fitness")
    principal=registry.authenticate(cfg["device_token"],"fitness","device")
    service=registry.fitness_service(principal)
    WhatsAppCoach(service)
    token=private_file(root/"meta.key")
    started=datetime.now(timezone.utc).isoformat()
    def authorized():
        day=today().isoformat()
        with service.connection() as c:
            row=c.execute("""SELECT m.id,l.sender,p.enabled,p.updated FROM members m
              JOIN coach_links l ON l.member_id=m.id LEFT JOIN coach_preferences p ON p.member_id=m.id
              WHERE m.reference='DEMO001' AND m.active=1 AND EXISTS(SELECT 1 FROM membership_periods v
              WHERE v.member_id=m.id AND v.starts<=? AND v.ends>=?)""",(day,day)).fetchone()
        if not row or row["sender"]!=args.phone:raise SystemExit("DEMO001 no coincide con destinatario autorizado o membresía no vigente")
        if row["enabled"]==0 and row["updated"] and row["updated"]>=started:
            raise SystemExit("Prueba detenida: socio solicitó PAUSA")
    authorized()
    os.umask(0o077)
    with (root/"coach-template-test.lock").open("a+") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit("Ya existe una prueba en ejecución")
        ledger=root/("coach-template-test-"+today().isoformat()+("-3min-20min" if args.three_minute_test else "")+".jsonl")
        if args.retry_template_rejected:
            try: prior=[json.loads(line) for line in ledger.read_text().splitlines()]
            except (OSError,ValueError):raise SystemExit("No existe registro verificable de rechazo anterior")
            if (len(prior)!=3 or prior[0].get("test")!="started"
                or prior[1].get("attempt")!=1 or prior[1].get("status")!="reserved"
                or prior[2].get("attempt")!=1 or prior[2].get("http")!=404
                or prior[2].get("code")!=132001):
                raise SystemExit("Reintento bloqueado: no se confirma rechazo inicial sin envíos aceptados")
            ledger=ledger.with_name(ledger.stem+"-corrected"+ledger.suffix)
        # Reserve one session per local day; an uncertain send must not be repeated blindly.
        try:fd=os.open(ledger,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError:raise SystemExit("Ya existe una prueba hoy; revisa el registro antes de repetir")
        with os.fdopen(fd,"w") as log:
            def record(data):
                line=json.dumps(data,ensure_ascii=False)
                log.write(line+"\n");log.flush();os.fsync(log.fileno());print(line,flush=True)
            start=time.monotonic()
            record({"test":"started","count":count,"interval_seconds":interval,"window_seconds":window})
            for i in range(count):
                delay=start+i*interval-time.monotonic()
                if delay>0:time.sleep(delay)
                if time.monotonic()-start>=window:raise SystemExit("Ventana de prueba finalizada")
                authorized()
                name=INTRO if i==0 else DAILY
                record({"attempt":i+1,"template":name,"status":"reserved"})
                try:receipt=send_template(cfg,token,args.phone,name,args.language)
                except HTTPError as e:
                    err={}
                    try:err=json.loads(e.read(65536)).get("error",{})
                    except Exception:pass
                    record({"attempt":i+1,"status":"rejected_or_uncertain","http":e.code,"code":err.get("code"),"subcode":err.get("error_subcode")})
                    raise SystemExit("Prueba detenida; no se reintenta")
                except Exception as e:
                    record({"attempt":i+1,"status":"uncertain","error_type":type(e).__name__})
                    raise SystemExit("Prueba detenida; no se reintenta")
                record({"attempt":i+1,"status":"accepted",**receipt})
            record({"test":"complete","accepted":count})
if __name__=="__main__":main()
