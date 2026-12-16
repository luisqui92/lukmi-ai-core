"""Read-only tenant-scoped member dossier and operational reports."""
import time
from fitness.members import Members,today
from fitness.settlements import Settlements
from fitness.face_pilot import FacePilot
from fitness.whatsapp_coach import WhatsAppCoach
from fitness.business import BusinessError

def initialize(s):
    Members(s);Settlements(s);FacePilot(s);WhatsAppCoach(s)

def dossier(s,member_id):
    s.ident(member_id)
    initialize(s)
    day=today().isoformat()
    with s.connection() as c:
        c.execute("BEGIN")
        m=c.execute("SELECT id,reference,name,active FROM members WHERE id=?",(member_id,)).fetchone()
        if not m:raise BusinessError("Socio no disponible")
        periods=[dict(r) for r in c.execute("SELECT plan_id,starts,ends,external_reference FROM membership_periods WHERE member_id=? ORDER BY starts DESC LIMIT 100",(member_id,))]
        payments=[dict(r) for r in c.execute("""SELECT s.amount_minor,s.bank_reference,s.verified_at,p.plan_id
          FROM manual_settlements s JOIN membership_periods p ON p.id=s.period_id
          WHERE p.member_id=? ORDER BY s.verified_at DESC LIMIT 100""",(member_id,))]
        attendance=[dict(r) for r in c.execute("SELECT status,created FROM attendance_requests WHERE reference=? ORDER BY created DESC LIMIT 100",(m["reference"],))]
        face=c.execute("SELECT count(*) FROM face_auto_grants WHERE member_id=? AND expires>?",(member_id,int(time.time()))).fetchone()[0]
        linked=bool(c.execute("SELECT 1 FROM coach_links WHERE member_id=?",(member_id,)).fetchone())
        coach=c.execute("SELECT enabled,reminder_time FROM coach_preferences WHERE member_id=?",(member_id,)).fetchone()
        valid=bool(m["active"] and c.execute("SELECT 1 FROM membership_periods WHERE member_id=? AND starts<=? AND ends>=?",(member_id,day,day)).fetchone())
    return {"member":dict(m),"valid":valid,"periods":periods,"payments":payments,"attendance":attendance,
            "face_grants":face,"whatsapp_linked":linked,"coach":dict(coach) if coach else None}

def report(s):
    initialize(s)
    day=today().isoformat()
    with s.connection() as c:
        c.execute("BEGIN")
        valid=c.execute("""SELECT count(*) FROM members m WHERE m.active=1 AND EXISTS(
          SELECT 1 FROM membership_periods p WHERE p.member_id=m.id AND p.starts<=? AND p.ends>=?)""",(day,day)).fetchone()[0]
        total=c.execute("SELECT count(*) FROM members WHERE active=1").fetchone()[0]
        payments=c.execute("SELECT count(*) AS count,coalesce(sum(amount_minor),0) AS amount_minor FROM manual_settlements").fetchone()
        entries=c.execute("SELECT count(*) FROM attendance_requests WHERE status='verified'").fetchone()[0]
        recent=[dict(r) for r in c.execute("""SELECT m.reference,m.name,s.amount_minor,s.verified_at
          FROM manual_settlements s JOIN membership_periods p ON p.id=s.period_id JOIN members m ON m.id=p.member_id
          ORDER BY s.verified_at DESC LIMIT 100""")]
    return {"active_members":total,"valid_members":valid,"verified_payments":dict(payments),"verified_entries":entries,"recent_payments":recent}
