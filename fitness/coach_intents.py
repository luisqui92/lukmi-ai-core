"""Local Spanish intent recognition. No external AI or free-text storage."""
from fitness.enrollment import normalize
import re

def intent(text):
    x=normalize(text)
    if x in {"hola","buenas","buenos dias","buenas tardes","buenas noches","ayuda","menu","hey"}:return "AYUDA"
    if x in {"baja","salir","cancelar suscripcion","no quiero recibir mas mensajes","no quiero mas mensajes","dejar de recibir mensajes"}:return "BAJA"
    if x in {"pausa","pausar recordatorios","no me envies recordatorios","deja de enviarme recordatorios"}:return "PAUSA"
    if x in {"entrene","ya entrene","hoy entrene","termine mi entrenamiento","hoy hice mi rutina"}:return "ENTRENE"
    if re.search(r"\b(?:vencimiento|vence|vigencia|membresia|renovacion)\b",x):return "MEMBRESIA"
    if re.search(r"\b(?:beneficios|wellness|cupones|descuentos|promociones)\b",x):return "BENEFICIOS"
    if re.search(r"\b(?:precio|precios|planes|cuanto cuesta|mensualidad|inscripcion|inscribirme)\b",x):return "PLANES"
    if re.search(r"\b(?:objetivo|quiero|me gustaria)\b",x):
        for term in ("fuerza","resistencia","movilidad"):
            if re.search(r"\b"+term+r"\b",x):return "OBJETIVO "+term.upper()
    if re.search(r"\b(?:rutina|ejercicios|entrenamiento|entrenar)\b",x):return "RUTINA"
    if re.search(r"\b(?:alimentacion|comida|comer|hidratarme|hidratacion)\b",x):return "ALIMENTACION"
    return None
