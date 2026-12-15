import unittest
from fitness.live_tools import build_setup
class ChangoTests(unittest.TestCase):
    def test_separate_profile(self):
        x=build_setup("gemini-test","chango")["setup"]
        self.assertEqual([d["name"] for group in x["tools"] for d in group["functionDeclarations"]],["cerrar_turno_chango","gesto_chango"])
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

    def test_presence_rearms_between_visitors(self):
        import shutil, subprocess
        from pathlib import Path
        node=shutil.which("node")
        if not node:self.skipTest("Node.js no disponible")
        js=Path(__file__).with_name("live_audio.js").read_text()
        step=js[js.index("function presenceStep("):js.index("function disablePresence(")]
        program="""
const assert=require('node:assert/strict');
let CHANGO=true, seenSince=null, absentSince=null, latched=false;
"""+step+"""
assert.equal(presenceStep(0,true,false),"");
assert.equal(presenceStep(1000,true,false),"start");
assert.equal(presenceStep(1500,true,true),"");
assert.equal(presenceStep(60000,true,false),"");
assert.equal(presenceStep(60250,false,false),"");
assert.equal(presenceStep(61000,false,false),"");
assert.equal(presenceStep(62000,true,false),"");
assert.equal(presenceStep(63000,true,false),"start");
assert.equal(presenceStep(63250,false,true),"");
assert.equal(presenceStep(65000,false,true),"");
assert.equal(presenceStep(70250,false,true),"finish");
CHANGO=false; seenSince=null; absentSince=null; latched=true;
assert.equal(presenceStep(0,false,false),"");
assert.equal(presenceStep(1500,false,false),"");
assert.equal(latched,true);
assert.equal(presenceStep(4000,false,false),"");
assert.equal(latched,false);
"""
        subprocess.run([node,"-e",program],check=True,capture_output=True,text=True,timeout=10)

    def test_shuffle_bag(self):
        from fitness.chango_show import ShuffleBag,DYNAMICS,INVITATIONS
        for values in (DYNAMICS,INVITATIONS):
            bag=ShuffleBag(values)
            last=None
            for _ in range(12):
                group=[bag.take() for _ in values]
                self.assertEqual(set(group),set(values))
                self.assertNotEqual(group[0],last)
                last=group[-1]

    def test_show_gesture_validation(self):
        from fitness.chango_stage import Visual
        from pydantic import ValidationError
        self.assertEqual(Visual(mode="speaking",energy=0,gesture="joy").gesture,"joy")
        with self.assertRaises(ValidationError):Visual(mode="idle",energy=0,gesture="other")

    def test_chango_accent_is_shared_and_isolated(self):
        from fitness.live_tools import CHANGO_ACCENT
        from pathlib import Path
        prompt=build_setup("gemini-test","chango")["setup"]["systemInstruction"]["parts"][0]["text"]
        self.assertTrue(prompt.startswith(CHANGO_ACCENT))
        self.assertIn("acento cochabambino",prompt)
        self.assertNotIn(CHANGO_ACCENT,build_setup("gemini-test","fitness")["setup"]["systemInstruction"]["parts"][0]["text"])
        self.assertIn('CHANGO_ACCENT+"Eres Chan’Go. Pronuncia',Path(__file__).with_name("live_gateway.py").read_text())
