"""Small verified municipal demo catalog. No real dispatch or ticket submission."""
import re,unicodedata
STATION="Paseo Aranjuez · avenida América (origen de referencia de la demo)"
PORTAL="https://www.gob.bo/tramites/rutas-de-transporte-publico"
POLICE="https://www.policia.bo/"
def norm(text):
    return " ".join(re.sub(r"[^a-z0-9 ]"," ","".join(c for c in unicodedata.normalize("NFKD",text.lower()) if not unicodedata.combining(c))).split())
def card(title,text,source="",url="",kind="info"):
    return {"title":title,"text":text,"source":source,"url":url,"kind":kind}
# Matched on normalized text. Prefer showing the emergency card by mistake over missing one.
EMERGENCY=re.compile(r"policia|emergencia|bombero|auxilio|socorro|ambulancia|"
    r"\b(?:incendi\w*|se quema\w*|quemando\w*|hay (?:fuego|humo)|explosion\w*|explot[oa]|fuga de gas|"
    r"rob[oa]|robos|roban\w*|robar\w*|robaron|robando\w*|asalt\w*|ladron\w*|ratero\w*|secuestr\w*|"
    r"accidente\w*|choque|chocaron|choco|atropell\w*|desmay\w*|inconsciente|infarto|no respira|"
    r"herid[oa]s?|sangr\w*|convulsion\w*|ahog\w*|apunal\w*|dispar(?:o|os|aron)|me pegan?|me pego|golpearon|"
    r"agresion\w*|violacion|violaron|violencia|amenaz\w*|suicid\w*|matar(?:me|lo|la)|"
    r"ayuda urgente|urgencias?)\b")
def lookup(text):
    q=norm(text)
    if EMERGENCY.search(q):
        return card("Emergencias · 110 / 119","Si es una emergencia real, llama desde un teléfono al 110 (Policía) o al 119 (Bomberos), según corresponda, o pide ayuda presencial. Este tótem es una demostración: no llama ni despacha ayuda. La ubicación real debe confirmarse.","Policía Boliviana",POLICE,"emergency")
    if any(x in q for x in ("bache","basura","luminaria","reportar","reporte")):
        return card("Reporte ciudadano · demostración","Puedes ensayar el reporte de un problema urbano indicando únicamente tipo de incidencia y referencia pública. No se enviará a la Alcaldía ni se emitirá un número de trámite real.","Prototipo LUKMI","","report")
    if any(x in q for x in ("micro","trufi","transporte","ruta","circunvalacion","linea","como llego")):
        if "circunvalacion" in q or "220" in q:
            return card("Micro 220 · variante rosada","El recorrido publicado por Trufi pasa por avenida América y Pando y continúa por Circunvalación. Verifica la parada, sentido y variante con el conductor. No tenemos GPS ni horarios en vivo.","Trufi App · trazado publicado","https://trufi.app/rutas/microbus-220/cochabamba:63:1:02/")
        if "alipio" in q or "micro g" in q:
            return card("Micro G · hacia Alipio Valencia Vega","El recorrido publicado incluye América y Pando, avenida América y Potosí y continúa hacia Alipio Valencia Vega. Confirma el sentido y la parada con el conductor.","Trufi App · trazado publicado","https://trufi.app/rutas/microbus-g/cochabamba:14:1:01/")
        return card("Transporte público","Dime tu destino. Esta demo tiene ejemplos verificados del 220 hacia Circunvalación y del G hacia Alipio Valencia Vega. Para otros destinos consulta el mapa de rutas; todavía no calculamos conexiones ni llegadas en vivo.","Portal de trámites del Estado · GAM Cochabamba",PORTAL)
    if any(x in q for x in ("cristo","teleferico","turismo","turistico","visitar","portales","plaza","turista")):
        return card("Conoce Cochabamba","Puedes visitar el Cristo de la Concordia en el cerro San Pedro, la plaza 14 de Septiembre y el Palacio Portales. Comprueba horarios y acceso antes de salir. No tenemos horarios turísticos en vivo.","Guía del Cristo de la Concordia","https://cristoconcordia.com/es/nearby")
    if any(x in q for x in ("tramite","impuesto","licencia","municipal","alcaldia","turno")):
        return card("Servicios municipales","Consulta requisitos y servicios disponibles en el portal oficial del Estado. La demo no genera turnos ni realiza trámites.","Gob.bo","https://www.gob.bo/")
    if any(x in q for x in ("farmacia","hospital","tienda","comercio","ubicacion","donde","cerca","baño","bano")):
        return card("Orientación urbana","El origen de referencia es Paseo Aranjuez, avenida América. No conocemos la orientación física de la tablet ni la disponibilidad actual de establecimientos. Abre el mapa para buscar el destino; verifica el camino antes de cruzar.","Mapa de referencia","https://www.openstreetmap.org/search?query=Paseo%20Aranjuez%20Cochabamba")
    return card("¿Cómo te ayudo?","Consulta transporte público, turismo, servicios municipales, orientación o reportes. No compartas datos privados. La ubicación de esta demo es referencial.")
