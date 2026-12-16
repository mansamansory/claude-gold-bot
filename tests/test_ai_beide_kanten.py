"""Eigenaar 15-12-2026: de AI moet kopen én verkopen herkennen en in beide richtingen posities openen."""
import json
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path

from core.timeutil import iso
from data.db import Database
from strategy.ai_learning import LABEL_RE, lessons_for_prompt, ensure_schema
from strategy.ai_trader import AITrader, balance, opportunities
from tests.test_ai_learning import T0, resp
from tests.test_ai_minder_handelen import Bar
from tests.test_core import FakeTG


class BalanceTest(unittest.TestCase):
    def test_higher_score_wins(self):
        d = balance({"actie": "SELL", "koop_score": 0.75, "verkoop_score": 0.4, "reden": "x"})
        self.assertEqual((d["actie"], d["voorkeur"], d["vertrouwen"]), ("BUY", "BUY", 0.75))
        self.assertIn("scores kozen BUY", d["reden"])

    def test_sell_when_sell_stronger(self):
        d = balance({"actie": "SELL", "koop_score": 0.2, "verkoop_score": 0.7})
        self.assertEqual((d["actie"], d["voorkeur"]), ("SELL", "SELL"))

    def test_niets_stays_niets_but_voorkeur_measured(self):
        d = balance({"actie": "NIETS", "koop_score": 0.55, "verkoop_score": 0.3})
        self.assertEqual((d["actie"], d["voorkeur"]), ("NIETS", "BUY"))

    def test_old_format_untouched(self):
        d = {"actie": "SELL", "voorkeur": "SELL", "vertrouwen": 0.8}
        self.assertEqual(balance(d), d)


class OpportunitiesTest(unittest.TestCase):
    def test_mirror(self):
        lv = {"nu": 4000.0, "vandaag": {"hoog": 4040, "laag": 3998, "nu_onder_hoog_usd": 40, "nu_boven_laag_usd": 2}}
        st = {"m15": {"sweep": "SWEEP_BODEM", "breuk": "CHOCH_OP", "candlekracht": {"verzwakking": True, "richting": "NEER"}}}
        k = opportunities(st, lv, {"pct_12u": -0.8})
        self.assertGreaterEqual(len(k["koop"]), 4)
        st2 = {"m15": {"sweep": "SWEEP_TOP", "breuk": "CHOCH_NEER", "candlekracht": {"verzwakking": True, "richting": "OP"}}}
        lv2 = {"nu": 4000.0, "vandaag": {"hoog": 4002, "laag": 3960, "nu_onder_hoog_usd": 2, "nu_boven_laag_usd": 40}}
        k2 = opportunities(st2, lv2, {"pct_12u": 0.8})
        self.assertEqual(len(k["koop"]), len(k2["verkoop"]))


class DirectionBrakeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.replies, self.sent = [], []
        cfg = {"regels": {"aan": False}, "enabled": True, "provider": "anthropic", "min_vertrouwen": 0.6, "max_posities": 5,
               "min_stop": "middel", "afkoelen_minuten": 0, "max_per_dag": 0}

        def post(body):
            self.sent.append(body)
            return resp(self.replies.pop(0))
        self.ai = AITrader(cfg, self.db, FakeTG(), "sk-test", post=post)
        ensure_schema(self.db.conn)

    def stops(self, side, n, start):
        for i in range(n):
            self.db._x("INSERT INTO ai_decisions(ts_utc, actie, status, schaduw_r) VALUES(?,?,?,?)",
                       (iso(start + timedelta(minutes=15 * i)), side, "geblokkeerd", -1.03))

    def ask(self, now, reply):
        self.replies.append(reply)
        self.ai.ask_async(now, {"prijs": {"mid": 4000.0}, "_trend_intern": {"uur": "BEARISH"}})
        for _ in range(200):
            if not self.ai._busy:
                break
            time.sleep(0.01)

    def test_three_sell_stops_close_only_sell(self):
        self.stops("SELL", 3, T0 - timedelta(hours=1))
        now = T0
        self.assertEqual(self.ai.closed_directions(now), ["SELL"])
        self.ask(now, {"actie": "SELL", "koop_score": 0.1, "verkoop_score": 0.8, "stop": "middel", "doel_x": 2,
                       "reden": "x"})
        self.assertEqual(self.ai.evaluate([Bar(now, 4000.0)], None).action, "HOLD")
        self.ask(now, {"actie": "BUY", "koop_score": 0.8, "verkoop_score": 0.1, "stop": "middel", "doel_x": 2,
                       "reden": "x"})
        self.assertEqual(self.ai.evaluate([Bar(now, 4000.0)], None).action, "BUY")
        self.assertNotIn(self.ai.closed_directions(now + timedelta(hours=4)), (["SELL"],))

    def test_win_in_between_keeps_open(self):
        self.stops("SELL", 2, T0 - timedelta(hours=2))
        self.db._x("INSERT INTO ai_decisions(ts_utc, actie, status, schaduw_r) VALUES(?,?,?,?)",
                   (iso(T0 - timedelta(minutes=20)), "SELL", "instap", 1.5))
        self.assertEqual(self.ai.closed_directions(T0), [])

    def test_trend_label_not_sent_to_model(self):
        self.ask(T0, {"actie": "NIETS", "koop_score": 0.3, "verkoop_score": 0.2, "stop": "middel", "doel_x": 2,
                      "reden": "x"})
        content = self.sent[-1]["messages"][0]["content"]
        self.assertNotIn("BEARISH", content)
        self.assertIn("richting_dicht", json.loads(content))


class LessonFilterTest(unittest.TestCase):
    def test_label_lessons_dropped(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Database(Path(tmp.name) / "t.sqlite")
        AITrader({"enabled": False}, db, FakeTG(), None, post=lambda b: {})
        ensure_schema(db.conn)
        db._x("INSERT INTO ai_lessen(ts_utc, besluit_id, r, soort, les) VALUES(?,?,?,?,?)",
              (iso(T0), 1, -1.0, "claude-richting", "KOPEN tegen bearish uur- én dagtrend faalde"))
        db._x("INSERT INTO ai_lessen(ts_utc, besluit_id, r, soort, les) VALUES(?,?,?,?,?)",
              (iso(T0), 2, -1.0, "claude-filter", "Na 3 gestopte voorstellen in één richting NIETS"))
        les = [x["les"] for x in lessons_for_prompt(db.conn)]
        self.assertEqual(les, ["Na 3 gestopte voorstellen in één richting NIETS"])
        self.assertTrue(LABEL_RE.search("Het trendlabel (uur/dag) is traag"))


if __name__ == "__main__":
    unittest.main()


class RulebookTest(unittest.TestCase):
    """Eigenaar 16-12-2026: AI handelt autonoom, maar puur binnen harde regels (R1-R6), afgedwongen door de code."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.ai = AITrader({"enabled": True, "provider": "anthropic", "max_posities": 10, "max_per_dag": 0,
                            "afkoelen_minuten": 0}, self.db, FakeTG(), "sk-test", post=lambda b: {})
        ensure_schema(self.db.conn)

    def p(self, **kw):
        base = {"actie": "BUY", "koop_score": 0.75, "verkoop_score": 0.3, "kansen_n": {"BUY": 2, "SELL": 0},
                "spread": 0.2}
        return {**base, **kw}

    def test_all_rules_met(self):
        self.assertIsNone(self.ai.rulebook(self.p(), [], T0))

    def test_r1_score_and_gap(self):
        self.assertTrue(self.ai.rulebook(self.p(koop_score=0.6), [], T0).startswith("R1"))
        self.assertTrue(self.ai.rulebook(self.p(koop_score=0.66, verkoop_score=0.5), [], T0).startswith("R1"))
        self.assertTrue(self.ai.rulebook({"actie": "BUY", "kansen_n": {"BUY": 1}}, [], T0).startswith("R1"))

    def test_r2_needs_concrete_reason(self):
        self.assertTrue(self.ai.rulebook(self.p(kansen_n={"BUY": 0, "SELL": 3}), [], T0).startswith("R2"))

    def test_r3_max_three_same_direction(self):
        from types import SimpleNamespace
        pos = [SimpleNamespace(side="BUY")] * 3
        self.assertTrue(self.ai.rulebook(self.p(), pos, T0).startswith("R3"))
        self.assertTrue(self.ai.rulebook(self.p(actie="SELL", koop_score=0.2, verkoop_score=0.8,
                                                kansen_n={"SELL": 1}), pos, T0).startswith("R7"))

    def test_r7_no_opposite_position(self):
        from types import SimpleNamespace
        self.assertTrue(self.ai.rulebook(self.p(), [SimpleNamespace(side="SELL")], T0).startswith("R7"))
        self.assertIsNone(self.ai.rulebook(self.p(), [SimpleNamespace(side="BUY")], T0))

    def test_r4_thirty_minutes_between_entries(self):
        self.db._x("INSERT INTO ai_decisions(ts_utc, actie, status) VALUES(?,?,?)",
                   (iso(T0 - timedelta(minutes=10)), "SELL", "instap"))
        self.assertTrue(self.ai.rulebook(self.p(), [], T0).startswith("R4"))
        self.assertIsNone(self.ai.rulebook(self.p(), [], T0 + timedelta(minutes=25)))

    def test_r5_spread(self):
        self.assertTrue(self.ai.rulebook(self.p(spread=0.9), [], T0).startswith("R5"))

    def test_r6_daily_stop(self):
        self.ai.ai_r_today = lambda now: -3.2
        self.assertTrue(self.ai.rulebook(self.p(), [], T0).startswith("R6"))

    def test_ai_r_today_from_trades(self):
        self.db._x("INSERT INTO orders(client_id, ticket, sl) VALUES(?,?,?)", ("CGB-AI-abc", 7, 3990.0))
        self.db._x("INSERT INTO trades(ticket, side, price_open, price_close, close_utc) VALUES(?,?,?,?,?)",
                   (7, "BUY", 4000.0, 3990.0, iso(T0)))
        self.assertAlmostEqual(self.ai.ai_r_today(T0 + timedelta(hours=1)), -1.0)


class ScoresSurviveValidateTest(unittest.TestCase):
    """16-12: hele keten antwoord → validate → pending → regelboek; de scores mogen onderweg niet verdwijnen."""

    def test_full_chain_entry_possible(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Database(Path(tmp.name) / "t.sqlite")
        reply = {"actie": "SELL", "voorkeur": "SELL", "koop_score": 0.2, "koop_reden": "-", "verkoop_score": 0.8,
                 "verkoop_reden": "breuk", "stop": "middel", "doel_x": 2, "vertrouwen": 0.8, "reden": "x",
                 "daghandel": "NIETS"}
        ai = AITrader({"enabled": True, "provider": "anthropic", "max_posities": 10, "max_per_dag": 0,
                       "afkoelen_minuten": 0}, db, FakeTG(), "sk", post=lambda b: resp(reply))
        ensure_schema(db.conn)
        ai.ask_async(T0, {"prijs": {"mid": 4000.0}, "kansen": {"koop": [], "verkoop": ["h1: choch neer (breuk omlaag)"]},
                          "spread": 0.2})
        for _ in range(200):
            if not ai._busy:
                break
            time.sleep(0.01)
        sig = ai.evaluate([Bar(T0, 4000.0)], None)
        self.assertEqual(sig.action, "SELL", sig.reason)
