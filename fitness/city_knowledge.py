"""Small verified municipal demo catalog. No real dispatch or ticket submission."""
import re,unicodedata
STATION="Paseo Aranjuez · avenida América (origen de referencia de la demo)"
PORTAL="https://www.gob.bo/tramites/rutas-de-transporte-publico"
POLICE="https://www.policia.bo/"
def norm(text):
    return " ".join(re.sub(r"[^a-z0-9 ]"," ","".join(c for c in unicodedata.normalize("NFKD",text.lower()) if not unicodedata.combining(c))).split())
def card(title,text,source="",url="",kind="info"):
    return {"title":title,"text":text,"source":source,"url":url,"kind":kind}
def lookup(text):
    q=norm(text)
    if any(x in q for x in ("policia","emergencia","bombero","auxilio","socorro","ambulancia")):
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


# Municipal knowledge entries: aliases, spoken answer, provenance.
# Source review: 2026-12-16. No live availability or personal records.
GAMC="https://www.gob.bo/entidades/gobierno-autonomo-municipal-de-cochabamba"
TOUR="https://www.cochabamba.bo/unidad/secretaria-desarrollo-productivo-turismo-cultura"
DEBT="https://www.gob.bo/tramites/consulta-de-deudas"
CATALOG=(
    ("Impuesto vehicular",("impuesto vehiculo","impuestos vehiculo","impuesto de mi auto","impuesto del auto","impuestos de mi vehiculo","deuda vehicular","ruat vehiculo","impuesto vehicular","impuesto de vehiculo"),"Ten a mano la placa. En RUAT entra a Vehículos y Pagos QR, introduce la placa y el código de verificación. Revisa las gestiones adeudadas, selecciona las que pagarás, genera el QR y págalo desde la aplicación de tu banco. Obtén el comprobante en Consulta Pagos. No puedo consultar tu saldo particular, pero puedo ofrecerte una simulación por voz.",DEBT),
    ("Impuesto de inmueble",("impuesto casa","impuesto inmueble","impuestos de mi casa","impuesto de mi casa","impuesto de inmueble","deuda inmueble","impuesto propiedad","impuesto terreno"),"Ten a mano el número de inmueble. En RUAT o INNOVA elige Inmuebles, identifica el bien y revisa las gestiones y montos. Selecciona las obligaciones habilitadas para pago y guarda el comprobante. No compartas aquí el identificador.",DEBT),
    ("Patentes municipales",("patente","patentes","deuda actividad economica","impuesto negocio"),"El municipio permite consultar deudas de patentes y actividades económicas en línea. No conozco el saldo ni el plazo específico de tu negocio.",DEBT),
    ("Pagos municipales",("pago en linea","pagar por qr","pagar con tarjeta","pagar fur","formulario unico de recaudacion","derecho de admision","fur"),"Para impuestos vehiculares, RUAT permite seleccionar gestiones, generar un QR, escanearlo con la banca móvil y obtener el comprobante en Consulta Pagos. Para conceptos habilitados como FUR y Derecho de Admisión, INNOVA ofrece QR o tarjeta. No genero códigos de cobro reales.","https://www.gob.bo/tramites/pagos-en-linea-innova"),
    ("Consulta de deudas",("deuda municipal","consulta de deudas","cuanto debo","deudas municipales"),"INNOVA ofrece la consulta de obligaciones tributarias de vehículos, inmuebles, patentes y actividades económicas. ¿De cuál de estos quieres orientación?",DEBT),
    ("Autorización de viaje nacional",("viaje de menor","viaje nacional","viaje de mi hijo","viajar con mi hijo","viajar con mi hija","permiso de viaje","autorizacion de viaje"),"El GAMC dispone de un trámite de autorización para viajes nacionales de menores cuando viajan con un solo progenitor o con otra persona. Confirma los requisitos de tu caso en INNOVA o la Defensoría. No me des datos del menor.","https://www.gob.bo/tramites/autorizacion-de-viaje-nacional-para-ninas-ninos-y-adolescentes-gamc"),
    ("Poda y tala",("podar","poda","talar","derribar arbol","cortar un arbol","tala"),"Para intervenir árboles de la vía pública existe una autorización municipal presencial. Consulta al Departamento de Gestión Ambiental antes de podar o talar.","https://www.gob.bo/tramites/autorizacion-de-poda-tala-o-derribo"),
    ("Mi Casa Segura",("mi casa segura","seguimiento casa segura"),"El municipio ofrece seguimiento digital de Mi Casa Segura. Revisa las etapas de tu solicitud en INNOVA usando tu número de trámite en privado.","https://www.gob.bo/tramites/mi-casa-segura"),
    ("Internet público",("wifi","wi fi","internet gratis","internet gratuito"),"INNOVA dispone de un mapa de puntos de WiFi público. No puedo verificar cuáles funcionan en este momento.","https://www.gob.bo/tramites/zonas-wifi"),
    ("Estacionamiento público",("estacionamiento","parqueo","estacionar"),"El municipio ofrece información y un mapa de estacionamientos públicos en su plataforma. No tengo disponibilidad en tiempo real.",GAMC),
    ("Reclamo ciudadano",("bache","basura","luminaria","alumbrado","reclamo","reportar","reporte","queja"),"El municipio tiene un canal digital de reclamos de servicios y transporte en INNOVA. Puedes ensayar conmigo describiendo el problema y una referencia pública, pero esta demostración no envía reclamos.","https://www.gob.bo/tramites/reclamos"),
    ("Registro ambiental",("cram","certificado ambiental","registro ambiental"),"El certificado ambiental municipal se relaciona con el impacto ambiental de una actividad económica. Consulta la ficha del GAMC para determinar si aplica a tu negocio.",GAMC),
    ("Trámites municipales",("licencia de funcionamiento","abrir un negocio","catastro","plano de mi casa","seguimiento de tramite","estado de mi tramite"),"El portal municipal reúne los trámites, sus requisitos y el seguimiento de solicitudes. No tengo confirmado el listado de documentos para tu caso; consulta la ficha específica antes de acudir.","https://www.gob.bo/tramites/tramites"),
    ("Contacto municipal",("telefono alcaldia","telefono de la alcaldia","contacto alcaldia","correo de la alcaldia","llamar a la alcaldia"),"La ficha del GAMC en Gob punto bo publica el teléfono local 4258030. Yo no realizo llamadas.",GAMC),
    ("Recaudaciones",("recaudaciones","oficina de impuestos","oficina de recaudacion"),"La Dirección de Recaudaciones figura en José Martí número 473, zona noroeste. Verifica el horario antes de ir.",GAMC),
    ("Subalcaldía Adela Zamudio",("adela zamudio","subalcaldia queru queru"),"La sede publicada de Adela Zamudio está en Uyuni 654, Queru Queru.",GAMC),
    ("Subalcaldía Tunari",("subalcaldia tunari","subalcaldia mayorazgo"),"La sede de Tunari figura en Jamank'aya 1561, Mayorazgo.",GAMC),
    ("Subalcaldía Valle Hermoso",("subalcaldia valle hermoso","subalcaldia alalay"),"La sede publicada está en Circuito Bolivia, zona Alalay.",GAMC),
    ("Subalcaldía Alejo Calatayud",("alejo calatayud","subalcaldia jayhuayco"),"La sede publicada está sobre Petrolera, en Jayhuayco.",GAMC),
    ("Subalcaldía Molle",("subalcaldia molle","subalcaldia la chimba"),"La sede publicada está sobre Beijing, en La Chimba.",GAMC),
    ("Subalcaldía Itocta",("itocta","subalcaldia itocta"),"La sede publicada está sobre Politécnico, en Valle Hermoso Oeste.",GAMC),
    ("Agua y alcantarillado",("semapa","fuga de agua","corte de agua","alcantarillado"),"SEMAPA es la entidad municipal de agua potable y alcantarillado. Consulta sus canales oficiales para averías o cortes. No tengo acceso a incidencias activas.",GAMC),
    ("Aseo urbano",("emsa","recoleccion de basura","horario de basura"),"EMSA es la empresa municipal de aseo. Verifica con ella el recorrido y horario de recolección de tu zona; no tengo la programación en vivo.",GAMC),
    ("Cristo de la Concordia",("cristo de la concordia","cristo","cerro san pedro"),"El Cristo de la Concordia está en el cerro San Pedro. Puedes consultar el acceso al monumento y al teleférico antes de salir; no tengo sus horarios o tarifas en vivo.","https://cristoconcordia.com/es"),
    ("Plaza 14 de Septiembre",("plaza 14 de septiembre","plaza principal","plaza catorce de septiembre"),"La plaza 14 de Septiembre es un punto central del casco histórico cochabambino, rodeado por edificios patrimoniales. Es un buen inicio para una visita cultural.","https://cristoconcordia.com/es/nearby/plaza-14-de-septiembre"),
    ("Palacio Portales",("palacio portales","portales"),"El Palacio Portales es una opción de visita cultural y patrimonial de Cochabamba. Confirma sus horarios y modalidad de visita antes de acudir.",TOUR),
    ("Convento Santa Teresa",("santa teresa","convento","museo santa teresa"),"El conjunto de Santa Teresa es un atractivo de patrimonio religioso e histórico. Consulta las condiciones de visita directamente con el museo.",TOUR),
    ("Museo de Historia Natural",("historia natural","alcides","museo de animales"),"El museo Alcides d'Orbigny es una opción cultural dedicada a la historia natural. Consulta su horario vigente antes de visitar.",TOUR),
)
_original_lookup=lookup

def lookup(text):
    q=norm(text)
    # Emergency takes precedence; routes must not be replaced by tourist descriptions.
    if any(x in q.split() for x in ("policia","emergencia","bombero","bomberos","auxilio","socorro","ambulancia")):
        return _original_lookup(text)
    if re.search(r"\b(micro|trufi|bus|linea|220|circunvalacion)\b",q) or "microbus" in q:
        return _original_lookup(text)
    candidates=[]
    for title,aliases,answer,url in CATALOG:
        for alias in aliases:
            if re.search(r"(?<!\w)"+re.escape(alias)+r"(?!\w)",q):
                candidates.append((len(alias.split()),len(alias),title,answer,url))
    if re.search(r"\b(vehiculo|vehicular|auto|carro|coche|movilidad|placa)\b",q) and re.search(r"\b(impuesto|impuestos|deuda|debo|pagar|pago|tributo|tributos)\b",q):
        title,_,answer,_=CATALOG[0]
        return card(title,answer,"RUAT · procedimiento de pago QR","https://www.ruat.gob.bo/pagosqr/InicioBusquedaVehiculo.jsf")
    if candidates:
        _,_,title,answer,url=max(candidates)
        if any(x in q for x in ("como llego","como llegar","que ruta","desde paseo")):
            answer+=" No tengo una ruta calculada desde tu ubicación."
        return card(title,answer,"Fuente pública consultada · 2026-12-16",url)
    return _original_lookup(text)
