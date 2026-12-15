import unittest
from fitness.live_tools import build_setup
class ChangoTests(unittest.TestCase):
    def test_separate_profile(self):
        x=build_setup("gemini-test","chango")["setup"]
        self.assertNotIn("tools",x)
        prompt=x["systemInstruction"]["parts"][0]["text"]
        for s in ("Chan’Go","Luis Quiroga","adivinanza","despídete"):self.assertIn(s,prompt)
        self.assertIn("tools",build_setup("gemini-test","fitness")["setup"])
