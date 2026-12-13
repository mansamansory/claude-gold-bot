import unittest

from tests.test_core import make_engine


class TG:
    def __init__(self):
        self.sent, self.buttons, self.photos, self.answers = [], [], [], []

    def send(self, t):
        self.sent.append(t)

    def send_buttons(self, t, rows):
        self.buttons.append((t, rows))
        return 1

    def remove_buttons(self, mid):
        pass

    def answer_callback(self, cid, t):
        self.answers.append(t)

    def send_photo(self, png, cap):
        self.photos.append(cap)
        return True


class TestAutoToggle(unittest.TestCase):
    def setUp(self):
        self.eng, self.br = make_engine("AUTO_DEMO")
        self.eng.tg = TG()
        self.eng.is_demo = True          # wordt normaal bij start uit het account gelezen

    def test_off_then_on_with_confirm(self):
        self.assertEqual(self.eng.mode, "AUTO_DEMO")
        self.eng.auto_panel()
        self.assertEqual(self.eng.tg.buttons[-1][1][0][0][1], "am:off")
        self.eng._handle_callback("am:off", "c1", 1)
        self.assertEqual(self.eng.mode, "SIGNAL_ONLY")
        self.eng._handle_callback("am:on", "c2", 2)
        self.assertEqual(self.eng.mode, "SIGNAL_ONLY")            # nog niet: eerst bevestigen
        self.eng._handle_callback("am:on2", "c3", 3)
        self.assertEqual(self.eng.mode, "AUTO_DEMO")

    def test_on_refused_when_config_not_auto(self):
        eng, _ = make_engine("SIGNAL_ONLY")
        eng.tg = TG()
        eng.is_demo = True
        eng._handle_callback("am:on2", "c", 1)
        self.assertEqual(eng.mode, "SIGNAL_ONLY")
        eng.auto_panel()
        self.assertTrue(any("kan niet" in t for t in eng.tg.sent))

    def test_chart_helper_never_raises(self):
        self.eng.chart = lambda t: (_ for _ in ()).throw(RuntimeError("x"))
        self.eng._send_chart_quiet("cap")                         # geen exceptie
        self.eng.chart = lambda t: (b"\\x89PNG", "c")
        self.eng._send_chart_quiet("cap")
        self.assertEqual(self.eng.tg.photos, ["cap"])


class TestBotOff(unittest.TestCase):
    def test_botuit_confirm_creates_stop(self):
        import tempfile
        from pathlib import Path
        eng, _ = make_engine("SIGNAL_ONLY")
        eng.tg = TG()
        d = Path(tempfile.mkdtemp())
        eng.stop_file = d / "STOP"
        eng._handle_callback("bs:x", "c", 1)
        self.assertFalse(eng.stop_file.exists())
        eng._handle_callback("bs:off2", "c", 1)
        self.assertTrue(eng.stop_file.exists())
        self.assertTrue(any("/botaan" in t for t in eng.tg.sent))


class TestOverview(unittest.TestCase):
    def test_alles_contains_all_sections(self):
        from strategy.factory import make_strategy
        from strategy.g1w3_learning import G1W3Learner
        eng, _ = make_engine("AUTO_DEMO")
        eng.is_demo = True
        eng.tg = TG()
        eng.strategy = make_strategy({"name": "WEEKEND_G1_W3_V1"})
        eng.learner = G1W3Learner(eng.db, eng.tg)
        txt = eng.overview()
        for part in ("BOT", "ACCOUNT", "POSITIES", "RESULTAAT", "STRATEGIE", "Volgende G1", "Volgende W3",
                     "Leerlus", "GEZONDHEID", "/help"):
            self.assertIn(part, txt)
        self.assertLess(len(txt), 4000)            # past in één Telegram-bericht
        eng._handle_callback("al:leren", "c", 1)
        self.assertTrue(any("LEERLUS" in t for t in eng.tg.sent))
