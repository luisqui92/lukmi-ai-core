import unittest,time,tempfile
from fitness.coach_intents import intent
from fitness.whatsapp_coach import WhatsAppCoach,RelayInput
from fitness.tenancy import TenantRegistry
from fitness.members import Members
class NaturalCoachTests(unittest.TestCase):
    def test_intents(self):
        for text,expected in [("¿Cuánto cuesta?","PLANES"),("¿Cuándo vence mi membresía?","MEMBRESIA"),("¿Qué descuentos tengo?","BENEFICIOS"),("Hoy entrené","ENTRENE"),("Quiero ganar fuerza","OBJETIVO FUERZA"),("¿Qué ejercicios hago?","RUTINA"),("¿Qué puedo comer?","ALIMENTACION"),("No quiero recibir más mensajes","BAJA")]:
            self.assertEqual(intent(text),expected,text)
    def test_dedicated_and_shared(self):
        with tempfile.TemporaryDirectory() as root:
            r=TenantRegistry(root);t=r.provision("Gym","fitness")
            p=r.authenticate(r.issue(t,"admin")[1],"fitness","admin")
            svc=r.fitness_service(p);svc.save_plan("month","Mensual",15000)
            Members(svc).register("TEST","Socio ficticio")
            c=WhatsAppCoach(svc)
            def send(text,n,dedicated=False):
                return c.receive(RelayInput(sender="59170000000",text=text,message_id=str(n),timestamp=int(time.time())),dedicated=dedicated)
            self.assertFalse(send("Hola",1)["handled"])
            self.assertIn("150 Bs",send("¿Cuánto cuesta?",2,True)["reply"])
            code=c.invite("TEST")["message"]
            self.assertIn("vinculado",send(code,3,True)["reply"])
            self.assertIn("fuerza",send("Quiero ganar fuerza",4,True)["reply"])
            self.assertIn("técnica",send("¿Qué ejercicios hago?",5,True)["reply"])
            self.assertFalse(send("Consulta clínica",6)["handled"])
            self.assertIn("desactivado",send("No quiero recibir más mensajes",7,True)["reply"])
