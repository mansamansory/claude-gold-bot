"""Richtingstoets AI: spiegelmeting (zelfde stop/doel, andere richting) en clusters van afhankelijke besluiten."""
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from core.evidence import ai_shadow_lines
from data.db import Database
from strategy.ai_learning import direction_test, stats
from strategy.ai_trader import AITrader
from tests.test_ai_learning import T0, bars, resp
from tests.test_core import FakeTG


class DirectionTestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.ai = AITrader({"enabled": True, "provider": "anthropic", "min_vertrouwen": 0.6}, self.db, FakeTG(),
                           "sk-test", post=lambda body: resp({}))
        self.L = self.ai.learner

    def add(self, ts, side, r, m, prijs=4000):
        self.db._x("INSERT INTO ai_decisions(ts_utc, actie, prijs, vertrouwen, reden, status, voorstel, sl_v, tp_v, "
                   "beeld, schaduw_r, spiegel_r, uitkomst) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (ts.isoformat(), side, prijs, 0.8, "x", "instap", side, 15, 30, json.dumps({}), r, m, "x"))

    def test_mirror_scored_together_with_shadow(self):
        self.db._x("INSERT INTO ai_decisions(ts_utc, actie, prijs, vertrouwen, reden, status, voorstel, sl_v, tp_v) "
                   "VALUES(?,?,?,?,?,?,?,?,?)", (T0.isoformat(), "SELL", 4000, 0.8, "x", "instap", "SELL", 15, 30))
        b = bars([(3995, 4005, 4000), (3998, 4031, 4030)])          # koers stijgt naar 4031
        self.L.score_pending(T0 + timedelta(hours=1), b)
        r, m = self.db.conn.execute("SELECT schaduw_r, spiegel_r FROM ai_decisions").fetchone()
        self.assertLess(r, -1)          # SELL: stop
        self.assertGreater(m, 1.9)      # spiegel BUY: doel (2R)

    def test_clusters_count_dependent_decisions_once(self):
        for k in range(30):              # 30 SELL-besluiten elk kwartier = één cluster
            self.add(T0 + timedelta(minutes=15 * k), "SELL", -1.0, 1.4)
        out = direction_test(self.db.conn)
        self.assertEqual(out["metingen"], 30)
        self.assertEqual(out["clusters"], 1)
        self.assertEqual(out["status"], "ONBEKEND")

    def test_verdict_wrong_and_right(self):
        for k in range(12):              # 12 onafhankelijke clusters (6 uur uit elkaar), steeds fout
            self.add(T0 + timedelta(hours=6 * k), "SELL" if k % 2 else "BUY", -1.0, 1.4 + 0.05 * (k % 3))
        self.assertEqual(direction_test(self.db.conn)["status"], "VERKEERD")
        self.db._x("DELETE FROM ai_decisions")
        for k in range(12):
            self.add(T0 + timedelta(hours=6 * k), "BUY", 1.5 + 0.05 * (k % 3), -1.0)
        self.assertEqual(direction_test(self.db.conn)["status"], "GOED")

    def test_noise_gives_no_edge_and_reported(self):
        for k in range(12):
            r = 1.5 if k % 2 else -1.0
            self.add(T0 + timedelta(hours=6 * k), "BUY", r, -1.0 if r > 0 else 1.5)
        self.assertEqual(direction_test(self.db.conn)["status"], "GEEN_VOORSPRONG")
        self.assertIn("richtingstoets", stats(self.db.conn))
        self.assertTrue(any("Richtingstoets" in x for x in ai_shadow_lines(self.db.conn)))


if __name__ == "__main__":
    unittest.main()
