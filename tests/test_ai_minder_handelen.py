"""AI minder en langer handelen (eigenaar 15-12-2026): klein→middel en afkoelen na een AI-verlies."""
import json
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path

from core.timeutil import parse_iso
from data.db import Database
from strategy.ai_trader import AITrader
from tests.test_ai_learning import T0, resp
from tests.test_core import FakeTG


class Bar:
    def __init__(self, t, c):
        self.open_utc, self.open, self.high, self.low, self.close, self.volume = t, c, c, c, c, 0


class MinderHandelenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.replies = []
        cfg = {"regels": {"aan": False}, "enabled": True, "provider": "anthropic", "min_vertrouwen": 0.6, "max_posities": 5,
               "min_stop": "middel", "afkoelen_minuten": 60, "max_per_dag": 0}
        self.ai = AITrader(cfg, self.db, FakeTG(), "sk-test", post=lambda body: resp(self.replies.pop(0)))

    def ask(self, now, stop="klein"):
        self.replies.append({"actie": "SELL", "voorkeur": "SELL", "stop": stop, "doel_x": 2, "vertrouwen": 0.8,
                             "reden": "test"})
        self.ai.ask_async(now, {"prijs": {"mid": 4000.0}})
        for _ in range(200):
            if not self.ai._busy:
                break
            time.sleep(0.01)

    def test_klein_becomes_middel(self):
        self.ask(T0)
        sig = self.ai.evaluate([Bar(T0, 4000.0)], None)
        self.assertEqual(sig.action, "SELL")
        self.assertAlmostEqual(sig.sl - 4000.0, 20.0, places=2)        # 0,5% van 4000, niet 0,3% (12)

    def test_groot_untouched(self):
        self.ask(T0, "groot")
        sig = self.ai.evaluate([Bar(T0, 4000.0)], None)
        self.assertAlmostEqual(sig.sl - 4000.0, 28.0, places=2)

    def test_cooldown_after_ai_loss_survives_restart(self):
        self.ai.trigger(T0, {"poot": "AI", "richting": "SELL", "resultaat_r": -1.0, "sluitreden": "SL"})
        self.assertEqual(parse_iso(self.db.get("ai_afkoelen_tot")), T0 + timedelta(minutes=60))
        t = T0 + timedelta(minutes=30)
        self.ai._trigger = None
        self.ask(t)
        sig = self.ai.evaluate([Bar(t, 4000.0)], None)
        self.assertEqual(sig.action, "HOLD")
        st = self.db.conn.execute("SELECT status FROM ai_decisions ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertEqual(st, "afkoelen na stop")
        ai2 = AITrader(self.ai.cfg, self.db, FakeTG(), "sk-test", post=lambda b: resp({}))   # 'herstart'
        self.assertTrue(ai2.cooling(T0 + timedelta(minutes=59)))
        self.assertFalse(ai2.cooling(T0 + timedelta(minutes=61)))

    def test_loss_pause_two_in_a_row(self):
        """Eigenaar 16-12 22:59: na te veel verlies 25 min pauze, daarna frisse blik."""
        self.ai.trigger(T0, {"poot": "AI", "richting": "SELL", "resultaat_r": -0.6})
        self.assertFalse(self.ai.loss_paused(T0 + timedelta(minutes=1)))            # één verlies: geen pauze
        t1 = T0 + timedelta(minutes=20)
        self.ai.trigger(t1, {"poot": "AIDAG", "richting": "BUY", "resultaat_r": -0.4})
        self.assertEqual(parse_iso(self.db.get("ai_verliespauze_tot")), t1 + timedelta(minutes=25))
        self.assertIsNone(self.ai._trigger)
        ai2 = AITrader(self.ai.cfg, self.db, FakeTG(), "sk-test", post=lambda b: resp({}))   # 'herstart'
        self.assertTrue(ai2.loss_paused(t1 + timedelta(minutes=24)))
        self.assertFalse(ai2.should_ask(t1 + timedelta(minutes=24)))
        self.assertFalse(ai2.loss_paused(t1 + timedelta(minutes=26)))
        self.assertTrue(ai2._fresh_after_pause)
        ai2.should_ask(t1 + timedelta(minutes=26))
        self.assertEqual(ai2._trigger["poot"], "PAUZE")                              # frisse blik als aanleiding
        self.assertEqual(self.db.get("ai_recente_uitslagen"), [])                    # schone lei

    def test_loss_pause_by_total_r_and_not_by_wins(self):
        self.ai.trigger(T0, {"poot": "AI", "resultaat_r": -1.2})
        self.ai.trigger(T0 + timedelta(minutes=10), {"poot": "AI", "resultaat_r": 1.5})
        self.assertFalse(self.ai.loss_paused(T0 + timedelta(minutes=11)))           # winst breekt de reeks
        self.ai.trigger(T0 + timedelta(minutes=30), {"poot": "AI", "resultaat_r": -0.9})
        self.assertTrue(self.ai.loss_paused(T0 + timedelta(minutes=31)))            # samen 2,1R verlies in 2 uur
        self.db.set("ai_verliespauze_tot", None)
        self.db.set("ai_recente_uitslagen", [])
        self.ai.trigger(T0, {"poot": "G1", "resultaat_r": -3.0})                    # andere poot telt niet
        self.assertFalse(self.ai.loss_paused(T0 + timedelta(minutes=1)))

    def test_loss_pause_blocks_entry(self):
        self.db.set("ai_verliespauze_tot", (T0 + timedelta(minutes=25)).isoformat())
        t = T0 + timedelta(minutes=5)
        self.ask(t, stop="middel")
        sig = self.ai.evaluate([Bar(t, 4000.0)], None)
        self.assertEqual(sig.action, "HOLD")
        st = self.db.conn.execute("SELECT status FROM ai_decisions ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertEqual(st, "verliespauze")

    def test_no_cooldown_after_win_or_other_leg(self):
        self.ai.trigger(T0, {"poot": "AI", "resultaat_r": 1.5})
        self.ai.trigger(T0, {"poot": "G1", "resultaat_r": -1.0})
        self.assertIsNone(self.db.get("ai_afkoelen_tot"))


if __name__ == "__main__":
    unittest.main()


class AfrondingTest(unittest.TestCase):
    def test_target_1_5x_never_rejected_by_rounding(self):
        from strategy.ai_learning import proposal
        from strategy.ai_trader import normalize, validate
        bad = 0
        for cents in range(300000, 420000, 7):            # koersen 3000-4200
            price = cents / 100
            for stop in ("klein", "middel", "groot"):
                for x in (1.5, 2, 3, 4):
                    d = normalize({"actie": "SELL", "voorkeur": "SELL", "stop": stop, "doel_x": x, "vertrouwen": 0.8,
                                   "reden": "t"}, price)
                    if validate(d, price, 0.6)["actie"] != "SELL" or proposal(d, price) is None:
                        bad += 1
        self.assertEqual(bad, 0)

    def test_log_example_from_pc(self):
        from strategy.ai_learning import proposal
        from strategy.ai_trader import validate
        d = {"actie": "SELL", "voorkeur": "BUY", "sl_afstand_usd": 18.44, "tp_afstand_usd": 27.65, "vertrouwen": 0.7}
        self.assertIsNotNone(proposal(d, 3688.0))            # 1 cent afrondingsverschil mag geen meting kosten
        self.assertEqual(validate(d, 3688.0, 0.6)["actie"], "SELL")


class OnbeperktAanroepenTest(unittest.TestCase):
    """Eigenaar 16-12 22:51: AI mag zoveel aanroepen als nodig (max_calls_per_dag 0)."""

    def test_zero_means_unlimited(self):
        import sqlite3
        from datetime import datetime, timezone
        from types import SimpleNamespace
        from strategy.ai_trader import AITrader
        now = datetime(2026, 12, 16, 14, 7, tzinfo=timezone.utc)          # woensdag, buiten de dagpauze
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE ai_decisions(ts_utc TEXT, variant TEXT)")
        conn.executemany("INSERT INTO ai_decisions VALUES(?, NULL)", [(now.isoformat(),)] * 300)
        for cap, expect in ((0, True), (200, False)):
            me = SimpleNamespace(enabled=True, braked=lambda: False, _busy=False, _asked_hour=None, provider="anthropic",
                                 cfg={"max_calls_per_dag": cap, "interval_minuten": 15, "minuut": 2},
                                 db=SimpleNamespace(conn=conn), _trigger=None, _last_forced=None)
            me._slot = lambda n, me=me: AITrader._slot(me, n)
            me._interval = lambda me=me: AITrader._interval(me)
            me._forced_due = lambda n, me=me: AITrader._forced_due(me, n)
            me.ensure_model = lambda: "n.v.t."
            me.loss_paused = lambda n: False
            me.leg = "AI"
            me._vsql = lambda: "COALESCE(NULL,'AI')=?"
            self.assertEqual(AITrader.should_ask(me, now), expect, cap)


class OefenmodusTest(unittest.TestCase):
    """Eigenaar 17-12 20:33: AI weer oefenen met trades op demo — neiging wordt oefentrade, R1/R2 vervallen."""

    def _ai(self, oefen):
        import tempfile
        from data.db import Database
        from strategy.ai_trader import AITrader
        from tests.test_core import FakeTG
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        db = Database(Path(d.name) / "b.sqlite")
        ans = {"actie": "NIETS", "voorkeur": "SELL", "koop_score": 0.45, "koop_reden": "x", "verkoop_score": 0.6,
               "verkoop_reden": "y", "stop": "middel", "doel_x": 2, "vertrouwen": 0.65, "reden": "wacht",
               "daghandel": "NIETS", "notitie": "n"}
        post = lambda b: {"content": [{"type": "text", "text": json.dumps(ans)}], "usage": {}}
        return AITrader({"enabled": True, "provider": "anthropic", "oefenmodus": oefen, "min_vertrouwen": 0.6,
                         "min_stop": "middel"}, db, FakeTG(), "sk", post=post)

    def test_lean_becomes_practice_trade(self):
        from datetime import datetime, timezone

        now = datetime(2026, 12, 17, 14, 2, tzinfo=timezone.utc)
        for oefen, want in ((True, "SELL"), (False, "HOLD")):
            ai = self._ai(oefen)
            ai._ask(now, {"prijs": {"mid": 4000.0}, "kansen": {"koop": [], "verkoop": []}, "spread": 0.2})
            sig = ai.evaluate([Bar(now, 4000.0)], None)
            self.assertEqual(sig.action, want, oefen)
            if oefen:
                self.assertTrue(sig.reason.startswith("AI") or "[oefen]" in sig.reason)
