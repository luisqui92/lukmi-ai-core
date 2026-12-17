"""Local demo incident register and sourced, ordered transit references."""
import sqlite3, secrets, time
from fitness.city_knowledge import norm

# Reference order is taken from the published Trufi traces, not live GPS.
P={"pando":"América y Pando","potosi":"América y Potosí","charles":"Plaza Charles de Gaulle","urquidi":"Rotonda América y Melchor Urquidi","tarija":"Plaza Tarija","circunvalacion":"Circunvalación y 6 de Junio","colon":"Plaza Colón","constitucion":"Plaza Constitución","quintanilla":"Plazuela Quintanilla","ubaldo":"Plaza Ubaldo Anze","heroinas":"Heroínas y Ayacucho","aroma":"Aroma y Ayacucho","valle":"Valle Hermoso (Rotonda)","petrolera":"Avenida Petrolera","alipio":"Calle Alipio Valencia Vega","beijing":"América y Beijing","juan":"América y Juan de la Rosa","blanco":"Blanco Galindo y Juan Pablo II","bateon":"Rotonda El Bateón","quijarro":"América y Antonio Quijarro","portales":"Andrés de Santa Cruz y Portales","atallpa":"Avenida Atahuallpa"}
ALIASES={"paseo aranjuez":"pando","aranjuez":"pando","america y pando":"pando","america y potosi":"potosi","pando":"pando","potosi":"potosi","plaza colon":"colon","colon":"colon","constitucion":"constitucion","quintanilla":"quintanilla","ubaldo anze":"ubaldo","heroínas":"heroinas","heroinas":"heroinas","aroma":"aroma","valle hermoso":"valle","petrolera":"petrolera","alipio":"alipio","charles de gaulle":"charles","melchor urquidi":"urquidi","plaza tarija":"tarija","circunvalacion":"circunvalacion","beijing":"beijing","juan de la rosa":"juan","blanco galindo":"blanco","bateon":"bateon","antonio quijarro":"quijarro","portales":"portales","atahuallpa":"atallpa"}
ROUTES=(
("220 rosado","hacia Circunvalación","https://trufi.app/rutas/microbus-220/cochabamba:63:1:02/",("colon","portales","charles","pando","urquidi","quijarro","tarija","circunvalacion","bateon")),
("121","hacia Alambrado","https://trufi.app/routes/trufi-121/16321198/",("circunvalacion","tarija","quijarro","urquidi","charles","portales","heroinas","aroma","petrolera","valle")),
("121","hacia Juan Aldon","https://trufi.app/rutas/trufi-121/cochabamba:32:0:01/",("valle","petrolera","aroma","colon","portales","charles","potosi","pando","urquidi","quijarro","tarija","circunvalacion")),
("G","hacia Avenida Arquímedes","https://trufi.app/routes/microbus-g/5387552/",("alipio","atallpa","potosi","ubaldo","quintanilla","constitucion","colon")),
("G","hacia Alipio Valencia Vega","https://trufi.app/rutas/microbus-g/cochabamba:14:1:01/",("colon","constitucion","quintanilla","ubaldo","pando","potosi","atallpa","alipio")),
("270","hacia Blanco Galindo, variante publicada","https://trufi.app/rutas/minibus-270/cochabamba:0:0:01/",("bateon","circunvalacion","tarija","urquidi","charles","beijing","juan","blanco")),
("114","hacia Avenida Uncia","https://trufi.app/rutas/trufi-114/cochabamba:52:0:01/",("charles","potosi","pando","urquidi","quijarro","tarija","petrolera","valle")),
)
def point(text):
    q=norm(text[:150])
    if q in P:return q
    return ALIASES.get(q)
def legs(a,b):
    out=[]
    for line,direction,url,stops in ROUTES:
        if a in stops and b in stops and stops.index(a)<stops.index(b):
            out.append({"linea":line,"sentido":direction,"subir_referencia":P[a],"bajar_referencia":P[b],"fuente":url,"tramos":stops.index(b)-stops.index(a)})
    return sorted(out,key=lambda x:x["tramos"])
def route(origin,destination):
    if not origin or not destination:
        return {"status":"missing","text":"Pregunta por el origen y destino. Usa referencias públicas, no domicilios."}
    a,b=point(origin),point(destination)
    if not a or not b:
        return {"status":"unknown","text":"No tengo ese punto en el catálogo de rutas. Pide otra referencia pública; no inventes un recorrido."}
    if a==b:return {"status":"same","text":"Ambas referencias coinciden; confirma la ubicación exacta."}
    notice="Trazados publicados por Trufi; referencias orientativas, sin GPS, tarifas ni frecuencias en vivo. Confirma sentido y punto seguro de subida con el conductor."
    direct=legs(a,b)
    if direct:return {"status":"direct","opciones":direct[:3],"notice":notice}
    for mid in P:
        if mid in (a,b):continue
        first,second=legs(a,mid),legs(mid,b)
        if first and second and first[0]["linea"]!=second[0]["linea"]:
            return {"status":"transfer","tramos":[first[0],second[0]],"notice":notice+" Confirma a pie el lugar de transbordo."}
    return {"status":"unknown","text":"No tengo un recorrido confirmado entre estas referencias."}

CATEGORIES={"bache":"Infraestructura vial","alumbrado":"Alumbrado público","basura":"Aseo urbano","agua":"Agua y alcantarillado","senalizacion":"Señalización vial"}
class Reports:
    def __init__(self,root):
        self.root=root
        self.draft=None
        self.last=None
    def run(self,action,category="",reference=""):
        notice="Registro local de demostración; no enviado a la Alcaldía."
        if action=="cancel":
            self.draft=None
            return {"status":"cancelled","notice":notice}
        if action=="status":
            return self.last or {"status":"none","notice":"No hay reporte confirmado en esta sesión."}
        if action=="prepare":
            self.draft=None
            if category not in CATEGORIES:
                return {"status":"missing","text":"Pregunta si se trata de bache, alumbrado, basura, agua o señalización."}
            loc=point(reference)
            if not loc:return {"status":"missing","text":"Pide una referencia pública disponible en el catálogo de la demo."}
            self.draft=(category,loc)
            return {"status":"confirm","categoria":CATEGORIES[category],"ubicacion":P[loc],"notice":notice,"next":"Lee el resumen y pregunta si autoriza guardarlo como demostración."}
        if action!="confirm" or not self.draft:
            return {"status":"not_confirmed","notice":"Primero prepara el reporte y solicita confirmación."}
        category,loc=self.draft
        code="DEMO-"+secrets.token_hex(3).upper()
        with sqlite3.connect(self.root/"city-reports-demo.sqlite",timeout=3) as db:
            db.execute("CREATE TABLE IF NOT EXISTS reports (code TEXT PRIMARY KEY, category TEXT, location TEXT, created INTEGER)")
            db.execute("DELETE FROM reports WHERE created < ?",(int(time.time())-86400,))
            if db.execute("SELECT COUNT(*) FROM reports").fetchone()[0]>=300:
                return {"status":"limit","notice":"Capacidad de demostración alcanzada."}
            db.execute("INSERT INTO reports VALUES (?,?,?,?)",(code,category,loc,int(time.time())))
        self.draft=None
        self.last={"status":"registered_demo","codigo":code,"categoria":CATEGORIES[category],"ubicacion":P[loc],"estado":"Guardado localmente, pendiente de integración","notice":notice}
        return self.last
