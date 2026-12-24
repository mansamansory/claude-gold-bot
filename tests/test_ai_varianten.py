"""Twee AI-varianten naast elkaar op demo (eigenaar 17-12-2026): A = poot AI (werkboek + trendregel),
B = poot AIB (werkboek v1). Eigen posities, pauzes, meting; zelfde regels."""
import json
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path

from core.engine import Engine
from data.db import Database
from strategy.ai_trader import AITrader
from strategy.multi_leg import MultiLegStrategy
from tests.test_ai_learning import T0, resp
from tests.test_core import FakeTG


class Bar:
    def __init__(self, t, c):
        self.open_utc, self.open, self.high, self.low, self.close, self.volume = t, c, c, c, c, 0


class P:
    def __init__(self, comment, side="SELL"):
        self.comment, self.side = comment, side


class VariantTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        base = {"regels": {"aan": False}, "enabled": True, "provider": "anthropic", "min_vertrouwen": 0.6,
                "max_posities": 5, "min_stop": "middel", "max_per_dag": 0, "extra_regels": ["TRENDREGEL-A"]}
        self.ra, self.rb = [], []
        self.a = AITrader(base, self.db, FakeTG(), "sk", post=lambda b: (self.ra.append(b), resp(self.reply))[1])
        self.db._x("INSERT INTO ai_werkboek(ts_utc, regels, toelichting, status) VALUES(?,?,?, 'vorig')",
                   (T0.isoformat(), json.dumps(["REGEL-V1"]), "v1"))
        self.db._x("INSERT INTO ai_werkboek(ts_utc, regels, toelichting, status) VALUES(?,?,?, 'actief')",
                   (T0.isoformat(), json.dumps(["REGEL-V3"]), "v3"))
        self.b = AITrader({**base, "extra_regels": [], "werkboek_versie": 1}, self.db, FakeTG(), "sk",
                          post=lambda b: (self.rb.append(b), resp(self.reply))[1], leg="AIB", learner=self.a.learner)
        self.reply = {"actie": "SELL", "voorkeur": "SELL", "stop": "middel", "doel_x": 2, "vertrouwen": 0.8, "reden": "x"}

    def wait(self, ai):
        for _ in range(300):
            if not ai._busy:
                return
            time.sleep(0.01)

    def test_prompts_differ(self):
        self.a.ask_async(T0, {"prijs": {"mid": 4000.0}})
        self.wait(self.a)
        self.b.ask_async(T0, {"prijs": {"mid": 4000.0}})
        self.wait(self.b)
        sa, sb = self.ra[0]["system"], self.rb[0]["system"]
        self.assertIn("REGEL-V3", sa)
        self.assertIn("TRENDREGEL-A", sa)
        self.assertIn("REGEL-V1", sb)
        self.assertNotIn("REGEL-V3", sb)
        self.assertNotIn("TRENDREGEL-A", sb)
        self.assertIs(self.b.learner, self.a.learner)

    def test_signals_and_records_per_variant(self):
        self.b.ask_async(T0, {"prijs": {"mid": 4000.0}})
        self.wait(self.b)
        sig = self.b.evaluate([Bar(T0, 4000.0)], None)
        self.assertEqual((sig.action, sig.meta["leg"]), ("SELL", "AIB"))
        row = self.db.conn.execute("SELECT variant, status FROM ai_decisions ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(row, ("AIB", "instap"))
        self.assertIsNone(self.b.day_pick)                       # daghandel alleen via variant A

    def test_pauses_are_separate(self):
        self.a.trigger(T0, {"poot": "AI", "resultaat_r": -1.0})
        self.a.trigger(T0 + timedelta(minutes=5), {"poot": "AI", "resultaat_r": -1.0})
        self.assertTrue(self.a.loss_paused(T0 + timedelta(minutes=6)))
        self.assertFalse(self.b.loss_paused(T0 + timedelta(minutes=6)))
        self.b.trigger(T0, {"poot": "AIB", "resultaat_r": -1.0})
        self.b.trigger(T0 + timedelta(minutes=5), {"poot": "AIDAG", "resultaat_r": -1.0})   # AIDAG hoort bij A
        self.assertFalse(self.b.loss_paused(T0 + timedelta(minutes=6)))
        self.b.trigger(T0 + timedelta(minutes=7), {"poot": "AIB", "resultaat_r": -1.0})
        self.assertTrue(self.b.loss_paused(T0 + timedelta(minutes=8)))

    def test_positions_per_leg_and_strategy(self):
        pos = [P("CGB-AI-1"), P("CGB-AIB-2"), P("CGB-AIDAG-3"), P("CGB-G1-4")]
        self.assertEqual([p.comment for p in Engine._ai_positions(pos)], ["CGB-AI-1"])
        self.assertEqual([p.comment for p in Engine._ai_positions(pos, "AIB")], ["CGB-AIB-2"])
        st = MultiLegStrategy({})
        self.assertIn("AIB", st.legs)
        st.ai, st.ai_b = self.a, self.b
        st.ai_open, st.ai_b_open = [], []
        out = st.evaluate_all([Bar(T0, 4000.0)], [], [], [], {})
        self.assertEqual({s.meta.get("leg") for s in out if s.meta.get("leg") in ("AI", "AIB")}, {"AI", "AIB"})


class AidagOefenTest(VariantTest):
    """Fout 24-12: het lokale model koos nooit een daghandel → AIDAG handelde nooit. In oefenmodus wordt de voorkeur van
    variant A de daghandelkeuze (de AIDAG-poot dwingt de DAG-regels verder zelf af)."""

    def test_oefenmodus_turns_preference_into_day_choice_for_A_only(self):
        self.a.cfg["oefenmodus"] = True
        self.b.cfg["oefenmodus"] = True
        self.reply = {"actie": "NIETS", "voorkeur": "SELL", "stop": "middel", "doel_x": 2, "vertrouwen": 0.8,
                      "reden": "x", "daghandel": "NIETS"}
        self.a.ask_async(T0, {"prijs": {"mid": 4000.0}})
        self.wait(self.a)
        self.assertEqual(self.a.pending["daghandel"], "SELL")
        self.b.ask_async(T0, {"prijs": {"mid": 4000.0}})
        self.wait(self.b)
        self.assertEqual(self.b.pending["daghandel"], "NIETS")

    def test_without_oefenmodus_model_choice_stays(self):
        self.reply = {"actie": "NIETS", "voorkeur": "SELL", "stop": "middel", "doel_x": 2, "vertrouwen": 0.8,
                      "reden": "x", "daghandel": "NIETS"}
        self.a.ask_async(T0, {"prijs": {"mid": 4000.0}})
        self.wait(self.a)
        self.assertEqual(self.a.pending["daghandel"], "NIETS")
