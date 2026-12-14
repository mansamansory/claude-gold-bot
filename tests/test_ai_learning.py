import json
import tempfile
import time
from pathlib import Path
import unittest
from datetime import datetime, timedelta, timezone

from core.models import Candle
from data.db import Database
from strategy.ai_learning import proposal, score, stats
from strategy.ai_trader import AITrader
from tests.test_core import FakeTG

UTC = timezone.utc
T0 = datetime(2026, 12, 15, 10, 2, tzinfo=UTC)


def bars(path, start=datetime(2026, 12, 15, 10, 15, tzinfo=UTC)):
    out = []
    for i, (lo, hi, cl) in enumerate(path):
        out.append(Candle(start + timedelta(minutes=15 * i), cl, hi, lo, cl, 0))
    return out


def resp(obj):
    return {"content": [{"type": "text", "text": json.dumps(obj)}], "usage": {"input_tokens": 1, "output_tokens": 1}}


class ScoreTest(unittest.TestCase):
    def test_target_stop_and_timeout(self):
        b = bars([(3995, 4005, 4000), (3998, 4031, 4030)])
        r = score("BUY", 4000, 15, 30, T0, b, T0 + timedelta(hours=1))
        self.assertEqual(r["uitkomst"], "doel")
        self.assertAlmostEqual(r["r"], 2 - 0.32 / 3650 * 4000 / 15, places=3)
        r = score("SELL", 4000, 15, 30, T0, b, T0 + timedelta(hours=1))
        self.assertEqual(r["uitkomst"], "stop")
        self.assertLess(r["r"], -1)
        same = bars([(3980, 4040, 4000)])                       # stop én doel in één candle → stop telt
        self.assertEqual(score("BUY", 4000, 15, 30, T0, same, T0 + timedelta(hours=1))["uitkomst"], "stop")
        flat = bars([(3999, 4001, 4000)] * 200)
        self.assertIsNone(score("BUY", 4000, 15, 30, T0, flat[:10], T0 + timedelta(hours=3)))   # nog open
        self.assertEqual(score("BUY", 4000, 15, 30, T0, flat, T0 + timedelta(hours=49))["uitkomst"], "48u")

    def test_proposal_also_for_nothing_hours(self):
        self.assertEqual(proposal({"actie": "NIETS", "voorkeur": "SELL", "sl_afstand_usd": 20, "tp_afstand_usd": 40},
                                  4000)["voorstel"], "SELL")
        self.assertIsNone(proposal({"actie": "NIETS", "voorkeur": "SELL", "sl_afstand_usd": 2, "tp_afstand_usd": 40}, 4000))
        self.assertIsNone(proposal({"actie": "NIETS"}, 4000))


class LearnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.tg = FakeTG()
        self.replies = []
        self.ai = AITrader({"enabled": True, "provider": "anthropic", "min_vertrouwen": 0.6}, self.db, self.tg,
                           "sk-test", post=lambda body: resp(self.replies.pop(0)))
        self.L = self.ai.learner

    def add(self, side, conf, r, versie=None, trend="BULLISH", ts=T0):
        self.db._x("INSERT INTO ai_decisions(ts_utc, actie, prijs, vertrouwen, reden, status, voorstel, sl_v, tp_v, "
                   "werkboek, beeld, schaduw_r, uitkomst) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (ts.isoformat(), "NIETS", 4000, conf, "x", "niets", side, 15, 30, versie,
                    json.dumps({"trend": {"uur": trend}}), r, "doel" if r and r > 0 else "stop"))

    def wait(self):
        for _ in range(100):
            if not self.ai._busy:
                return
            time.sleep(0.01)

    def test_decision_records_proposal_and_gets_scored(self):
        self.ai.pending = None
        self.replies.append({"actie": "NIETS", "voorkeur": "BUY", "sl_afstand_usd": 15, "tp_afstand_usd": 30,
                             "vertrouwen": 0.3, "reden": "twijfel"})
        self.ai._ask(T0, {"prijs": {"mid": 4000}, "trend": {"uur": "BULLISH"}, "h1_laatste_48": [["x", 1, 2, 0, 1.5]]})
        bar = Candle(T0 + timedelta(minutes=1), 4000, 4000, 4000, 4000, 0)
        self.ai.evaluate([bar])
        row = self.db.conn.execute("SELECT voorstel, sl_v, beeld FROM ai_decisions").fetchone()
        self.assertEqual(row[0], "BUY")
        self.assertIn("BULLISH", row[2])
        n = self.L.score_pending(T0 + timedelta(hours=1), bars([(3995, 4031, 4030)]))
        self.assertEqual(n, 1)
        self.assertGreater(stats(self.db.conn)["gem_r"], 1.9)

    def test_reflection_stores_lesson_and_snapshot_shows_it(self):
        self.add("BUY", 0.7, -1.02)
        self.replies.append({"les": "Niet kopen vlak onder de top van gisteren", "soort": "filter"})
        self.assertTrue(self.L.maybe_reflect(T0 + timedelta(hours=3)))
        self.wait()
        les = self.db.conn.execute("SELECT les, r FROM ai_lessen").fetchall()
        self.assertEqual(les[0][0], "Niet kopen vlak onder de top van gisteren")
        self.assertFalse(self.L.maybe_reflect(T0 + timedelta(hours=3)))   # al gereflecteerd
        from strategy.ai_trader import build_snapshot
        snap = build_snapshot(T0, None, [], [], [], {}, self.db)
        self.assertEqual(snap["jouw_recente_lessen"][0]["uitkomst_r"], -1.02)
        self.assertEqual(snap["jouw_gemeten_resultaten"]["n"], 1)

    def test_model_does_not_calculate_prices(self):
        from strategy.ai_trader import normalize
        d = normalize({"actie": "NIETS", "voorkeur": "BUY", "stop": "middel", "doel_x": 3, "vertrouwen": .5}, 4000)
        self.assertEqual((d["sl_afstand_usd"], d["tp_afstand_usd"]), (20.0, 60.0))
        self.assertEqual(proposal(d, 4000)["voorstel"], "BUY")
        self.assertEqual(normalize({"stop": "groot", "doel_x": 99}, 4000)["tp_afstand_usd"], 112.0)   # max 4x

    def test_weekend_review_builds_workbook_into_prompt(self):
        for i in range(20):
            self.add("BUY" if i % 2 else "SELL", 0.5, 1.0 if i % 2 else -1.0)
        sat = datetime(2026, 12, 19, 15, 0, tzinfo=UTC)
        self.replies.append({"regels": ["Alleen kopen met de uurtrend mee", "  "], "toelichting": "kopen werkte"})
        self.assertTrue(self.L.maybe_review(sat))
        self.wait()
        v, rules = self.L.active()
        self.assertEqual((v, rules), (1, ["Alleen kopen met de uurtrend mee"]))
        self.assertIn("workbook v1", self.L.prompt_addition())
        self.assertFalse(self.L.maybe_review(sat + timedelta(hours=1)))   # max één keer per week
        self.assertFalse(self.L.maybe_review(datetime(2026, 12, 16, 15, 0, tzinfo=UTC)))   # doordeweeks niet

    def test_too_little_data_no_workbook(self):
        self.add("BUY", 0.5, 1.0)
        self.assertFalse(self.L.maybe_review(datetime(2026, 12, 19, 15, 0, tzinfo=UTC)))
        self.assertIn("niet bijgewerkt", self.tg.sent[-1])

    def test_automatic_rollback_when_new_version_worse(self):
        now = datetime(2026, 12, 19, tzinfo=UTC)
        self.L.activate(["regel A"], "", now)
        self.L.activate(["regel B"], "", now)
        for _ in range(30):
            self.add("BUY", 0.7, 0.3, versie=1)
            self.add("BUY", 0.7, -0.4, versie=2)
        self.assertIn("teruggedraaid", self.L.check_rollback())
        self.assertEqual(self.L.active(), (1, ["regel A"]))

    def test_commands_and_honest_status(self):
        self.add("BUY", 0.8, 1.5)
        out = self.ai.command("/ai leer")
        self.assertIn("ONBEWEZEN", out)
        self.assertIn(">=0.8", out)
        self.assertIn("Nog geen werkboek", self.ai.command("/ai werkboek"))
        self.assertIn("nog geen werkboek", self.ai.command("/ai terug").lower())


class SchemaTest(unittest.TestCase):
    def test_ollama_forced_to_fill_all_fields(self):
        from unittest import mock
        from strategy.ai_trader import DECISION_SCHEMA
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Database(Path(tmp.name) / "t.sqlite")
        ai = AITrader({"enabled": True}, db, FakeTG(), None)
        sent = {}

        class R:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"message": {"content": "{}"}}).encode()

        def fake(req, timeout=0):
            sent.update(json.loads(req.data))
            return R()
        with mock.patch("urllib.request.urlopen", fake):
            ai._ollama_post({"system": "s", "messages": []})
        self.assertEqual(sent["format"], DECISION_SCHEMA)
        self.assertIn("voorkeur", sent["format"]["required"])


if __name__ == "__main__":
    unittest.main()
