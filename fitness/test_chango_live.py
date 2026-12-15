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
