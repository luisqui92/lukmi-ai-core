import json,tempfile,time,unittest
from pathlib import Path
from fitness.tenancy import TenantRegistry
from fitness.members import Members
from fitness.whatsapp_coach import WhatsAppCoach,RelayInput
from fitness.coach_ai import enhance,route

class CoachAITests(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(route("¿Qué ejercicios hago?"),"training")
        self.assertEqual(route("¿Qué puedo comer?"),"food")
        self.assertEqual(route("Soy principiante","training"),"training")
        self.assertEqual(route("Tengo 30 minutos","training"),"training")
        self.assertEqual(route("¿Cuándo vence mi membresía?"),"")
        self.assertEqual(route("Cuéntame de política"),"")
        self.assertEqual(route("Tengo dolor de espalda"),"safety")
    def test_safety_variants(self):
        for text in ("me duele la rodilla, ¿qué ejercicio hago?","tengo lesiones, ¿qué rutina hago?","estoy lesionada, ¿qué ejercicios hago?",
                     "tengo dolores en la espalda","soy hipertenso, ¿qué rutina hago?","me lastimé el hombro entrenando",
                     "me siento mareada al entrenar","tengo 15 años, ¿qué rutina hago?"):
            with self.subTest(text):
                self.assertEqual(route(text),"safety")
        for text in ("rutina de peso muerto","tengo 30 años, ¿qué rutina hago?","ejercicios de pecho y espalda"):
            with self.subTest(text):
                self.assertEqual(route(text),"training")
    def test_context_and_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);r=TenantRegistry(root/"commercial")
            t=r.provision("Demo","fitness");p=r.authenticate(r.issue(t,"admin")[1],"fitness","admin")
            svc=r.fitness_service(p);Members(svc).register("DEMO001","Demo")
            c=WhatsAppCoach(svc)
            def message(text,n):
                return RelayInput(sender="59170000000",message_id=str(n),timestamp=int(time.time()),text=text)
            c.receive(message(c.invite("DEMO001")["message"],1))
            c.receive(message("Quiero ganar fuerza",2),dedicated=True)
            for name,value in [("coach-ai.json",json.dumps({"enabled":True,"pilot_reference":"DEMO001"})),("live.key","test")]:
                path=root/name;path.write_text(value);path.chmod(0o600)
            seen=[]
            def fake(key,model,text,context):
                seen.append(context);return "Respuesta personalizada"
            for n,txt in enumerate(["¿Qué ejercicios hago?","Soy principiante","Tengo 30 minutos"],3):
                b=message(txt,n)
                self.assertEqual(enhance(svc,root,b,c.receive(b,dedicated=True),dedicated=True,generate_fn=fake),"Respuesta personalizada")
            self.assertEqual(seen[-1]["nivel"],"principiante")
            self.assertEqual(seen[-1]["minutos_disponibles"],30)
            self.assertEqual(seen[-1]["objetivo"],"fuerza")
            b=message("¿Cuándo vence mi membresía?",6)
            result=c.receive(b,dedicated=True)
            self.assertEqual(enhance(svc,root,b,result,dedicated=True,generate_fn=fake),result["reply"])
            with svc.connection() as db:db.execute("UPDATE coach_ai_budget SET calls=30")
            b=message("¿Qué ejercicios hago?",7);result=c.receive(b,dedicated=True)
            self.assertEqual(enhance(svc,root,b,result,dedicated=True,generate_fn=fake),result["reply"])
            self.assertEqual(len(seen),3)
