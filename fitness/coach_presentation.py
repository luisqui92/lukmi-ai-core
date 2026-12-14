"""ATLETIKA pilot conversation presentation. Never store message text."""
import re
import time
from fitness.enrollment import normalize
from fitness.whatsapp_coach import digest

BRAND="Centro Wellness ATLETIKA"
HELLOS={"hola","buenas","buenos dias","buenas tardes","buenas noches","hey"}
def present(service,sender,text,answer,*,dedicated=False):
    if not answer or not dedicated:return answer
    stamp=int(time.time())
    with service.connection() as c:
        c.execute("CREATE TABLE IF NOT EXISTS coach_contact_activity(sender_hash TEXT PRIMARY KEY, updated INTEGER NOT NULL)")
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM coach_contact_activity WHERE updated<?",(stamp-7*86400,))
        key=digest(sender)
        previous=c.execute("SELECT updated FROM coach_contact_activity WHERE sender_hash=?",(key,)).fetchone()
        c.execute("INSERT INTO coach_contact_activity VALUES(?,?) ON CONFLICT(sender_hash) DO UPDATE SET updated=excluded.updated",(key,stamp))
    raw=re.sub(r"(?i)^GYM\s+","",text.strip())
    if normalize(raw) in HELLOS:
        if not previous or stamp-previous[0]>=6*3600:
            return "¡Hola! Soy el asistente virtual de Centro Wellness ATLETIKA. ¿En qué puedo ayudarte hoy? "+("Solicita tu código en recepción para consultar tus datos de socio." if "vinculaci" in answer.lower() else "Podemos hablar de tu entrenamiento, alimentación o membresía.")
        return "¿En qué te ayudo? Podemos continuar con tu entrenamiento o tus consultas del gimnasio."
    answer=re.sub(r"(?i)\b(?:LUKMI|LU[KZ] ?MI) Fitness\b",BRAND,answer)
    answer=re.sub(r"(?i)^\s*[¡!¿?*]*(?:hola|buenos días|buenas tardes|buenas noches)[!¡,.:;\s*]*(?:qué gusto saludarte[!¡,.:;\s*]*)?","",answer).strip()
    answer=re.sub(r"(?i)^\s*(?:soy (?:el )?(?:nuevo )?(?:asistente virtual|entrenador virtual|asistente|coach)(?: de)?\s+(?:Centro Wellness ATLETIKA|Athletika Wellness)|soy (?:Centro Wellness ATLETIKA|Athletika Wellness))[!¡,.:;\s]*","",answer).strip()
    answer=re.sub(r"(?i)^Centro Wellness ATLETIKA:\s*","",answer).strip()
    return answer or "¿En qué puedo ayudarte con tu entrenamiento?"
