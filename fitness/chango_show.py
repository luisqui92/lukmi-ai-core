"""Bounded show variety. Only in-memory choices; no visitor identity or transcripts."""
import random

class ShuffleBag:
    def __init__(self, values):
        self.values=tuple(values)
        if not self.values:raise ValueError("Empty bag")
        self.pending=[]
        self.last=None
    def take(self):
        if not self.pending:
            self.pending=list(self.values)
            random.shuffle(self.pending)
            if len(self.pending)>1 and self.pending[-1]==self.last:
                self.pending[-1],self.pending[0]=self.pending[0],self.pending[-1]
        self.last=self.pending.pop()
        return self.last

DYNAMICS=(
    "Una adivinanza breve y familiar; espera la respuesta, da una pista si hace falta.",
    "Un chiste corto e inocente, luego una pregunta amistosa.",
    "Una pregunta de cultura general sencilla y verificable; espera la respuesta.",
    "Un reto de palabras rápido, sin exigir movimientos físicos ni datos personales.",
    "Una charla espontánea sobre gustos cotidianos, sin hacer una entrevista."
)
INVITATIONS=(
    "¡Hola! ¿Quién se anima a conversar conmigo?",
    "¡Ey! Acérquense, tengo un desafío para ustedes.",
    "¡A ver! ¿Quién me sorprende con una buena respuesta?",
    "¡No sean tímidos! Soy Chan’Go, vengan a conversar.",
    "¡Hola, Cochabamba! ¿Quién quiere jugar un ratito?",
    "¡Qué buena tarde para conversar! ¿Se animan?",
    "Tengo un chiste y un reto. ¿Quién se acerca?",
    "Estoy en pruebas. ¡Vengan a conocerme!"
)
