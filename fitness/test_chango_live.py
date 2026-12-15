import unittest
from fitness.live_tools import build_setup
class ChangoTests(unittest.TestCase):
    def test_separate_profile(self):
        x=build_setup("gemini-test","chango")["setup"]
        self.assertEqual([d["name"] for group in x["tools"] for d in group["functionDeclarations"]],["cerrar_turno_chango"])
        prompt=x["systemInstruction"]["parts"][0]["text"]
        for s in ("Chan’Go","Luis Quiroga","adivinanza","despídete"):self.assertIn(s,prompt)
        self.assertIn("tools",build_setup("gemini-test","fitness")["setup"])

    def test_visual_limits(self):
        from fitness.chango_stage import Visual
        from pydantic import ValidationError
        self.assertEqual(Visual(mode="listening",energy=0,look=.5).look,.5)
        with self.assertRaises(ValidationError):Visual(mode="speaking",energy=0,look=2)

    def test_group_greeting(self):
        from fitness.live_gateway import chango_greeting
        self.assertIn("¿Cómo están?",chango_greeting(True))
        self.assertIn("¿Cómo estás?",chango_greeting(False))
        self.assertIn("ustedes",chango_greeting(True))

    def test_lip_frame_limits(self):
        from fitness.chango_stage import Visual,LipFrame
        from pydantic import ValidationError
        self.assertEqual(Visual(mode="speaking",energy=0,frames=[{"t":123,"a":.4,"r":.2}]).frames[0].a,.4)
        with self.assertRaises(ValidationError):LipFrame(t=123,a=1.1,r=0)
        with self.assertRaises(ValidationError):Visual(mode="speaking",energy=0,frames=[{"t":123,"a":0,"r":0}]*61)

    def test_city_vision_is_not_live(self):
        prompt=build_setup("gemini-test","chango")["setup"]["systemInstruction"]["parts"][0]["text"]
        for phrase in ("prueba técnica","plaza de comidas","pagos por QR","micros","trámites","recargas de crédito","objetivos futuros","no recibas pedidos ni cobros reales"):
            self.assertIn(phrase,prompt)
        self.assertNotIn("plaza de comidas",build_setup("gemini-test","fitness")["setup"]["systemInstruction"]["parts"][0]["text"])
