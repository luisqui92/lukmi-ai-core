import tempfile,unittest,time
from datetime import datetime,timezone,date
from fitness.tenancy import TenantRegistry
from fitness.members import Members
from fitness.whatsapp_coach import WhatsAppCoach,RelayInput
from fitness.coach_presentation import present
from fitness.coach_reminders import run,INTRO,DAILY
class ReminderTests(unittest.TestCase):
    def test_daily_and_pause(self):
        with tempfile.TemporaryDirectory() as root:
            r=TenantRegistry(root);t=r.provision("Gym","fitness")
            p=r.authenticate(r.issue(t,"admin")[1],"fitness","admin")
            s=r.fitness_service(p);s.save_plan("month","Mensual",15000)
            m=Members(s);mid=m.register("DEMO001","Demo")["id"]
            m.record_period(mid,"month",date(2026,12,1),date(2027,1,1),"DEMO","demo")
            w=WhatsAppCoach(s);phone="59170000000"
            def msg(text,n):
                return w.receive(RelayInput(sender=phone,message_id=str(n),timestamp=int(time.time()),text=text),dedicated=True)
            msg(w.invite("DEMO001")["message"],1)
            sent=[]
            config={"enabled":True,"mode":"pilot","max_daily":1}
            first=datetime(2026,12,14,12,5,tzinfo=timezone.utc)
            second=datetime(2026,12,15,12,5,tzinfo=timezone.utc)
            send=lambda *args:sent.append(args)
            self.assertEqual(run(s,config,send,at=first,apply=True)["eligible"],0)
            msg("ACTIVAR RECORDATORIOS",2)
            self.assertEqual(run(s,config,send,at=first)["eligible"],1)
            self.assertEqual(sent,[])
            self.assertEqual(run(s,config,send,at=first,apply=True)["accepted"],1)
            self.assertEqual(run(s,config,send,at=first,apply=True)["accepted"],0)
            self.assertEqual(run(s,config,send,at=second,apply=True)["accepted"],1)
            self.assertEqual([x[1] for x in sent],[INTRO,DAILY])
            msg("PAUSA",3)
            self.assertEqual(run(s,config,send,at=datetime(2026,12,16,12,5,tzinfo=timezone.utc),apply=True)["eligible"],0)
    def test_no_repeated_greeting(self):
        with tempfile.TemporaryDirectory() as root:
            r=TenantRegistry(root);t=r.provision("Gym","fitness")
            p=r.authenticate(r.issue(t,"admin")[1],"fitness","admin")
            s=r.fitness_service(p);phone="59170000000"
            self.assertIn("Soy el asistente",present(s,phone,"Hola","LUKMI Fitness: ayuda",dedicated=True))
            self.assertEqual(present(s,phone,"¿Qué ejercicios?","¡Hola! Qué gusto saludarte. Haz sentadillas.",dedicated=True),"Haz sentadillas.")
            self.assertNotIn("Soy el asistente",present(s,phone,"Hola","LUKMI Fitness: ayuda",dedicated=True))
