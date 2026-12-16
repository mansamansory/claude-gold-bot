"""Oefenarena (eigenaar 15-12-2026 20:46): 24/7 papieren oefentrades op de live koers, evolutie, eerlijk oordeel."""
import json
import random
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.livefeed import LiveFeed
from data.db import Database
from strategy.oefenarena import Arena, holds, mutate, random_rule, features
from tests.test_core import FakeTG

T0 = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)
MS0 = int(T0.timestamp() * 1000)


class Feed(LiveFeed):
    def __init__(self):
        super().__init__()
        self.src = 0

    def add(self, sec, bid, spread=0.2):
        self.src += 1
        self.ingest([(MS0 + int(sec * 1000), bid, bid + spread, self.src)])


class ArenaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.tg = FakeTG()
        self.a = Arena(self.db, self.tg, {"spelers": 6, "evolutie_uren": 4}, seed=1)

    def one_player(self, rule):
        self.a.players.clear()
        pid = self.a._born(rule, None)
        return pid

    def test_population_created_and_persisted(self):
        n = self.db.conn.execute("SELECT COUNT(*) FROM arena_spelers WHERE status='actief' AND familie='vrij'").fetchone()[0]
        self.assertEqual(n, 6)
        b = Arena(self.db, self.tg, {"spelers": 6}, seed=2)          # herstart: zelfde spelers terug
        self.assertEqual(len(b.players), len(self.a.players))
        self.assertEqual(len(b._fam_players("vrij")), 6)

    def test_buy_hits_target_tick_precise_with_costs(self):
        pid = self.one_player({"voorwaarden": [["k1", ">", 0.5]], "richting": "BUY", "stop_pct": 0.0025,
                               "doel_x": 2.0, "max_min": 60})
        f = Feed()
        for s in range(0, 4 * 3600 + 120, 30):                       # 4 uur vlak (geschiedenis voor de kenmerken)
            f.add(s, 4000.0)
        t = 4 * 3600 + 120
        self.a.step(T0, f, atr=2.0)                                   # eerst 'onwaar' zien
        f.add(t + 1, 4003.0)                                          # sterke minuut omhoog → voorwaarde wordt waar
        self.a.step(T0 + timedelta(seconds=1), f, atr=2.0)
        self.assertIn(pid, self.a.open)
        o = self.a.open[pid]
        self.assertAlmostEqual(o["px"], 4003.2)                       # instap op de ASK
        f.add(t + 2, o["tp"] - 0.01)                                  # net niet
        f.add(t + 3, o["tp"] + 0.05)                                  # doel geraakt (bid)
        self.a.step(T0 + timedelta(seconds=3), f, atr=2.0)
        self.assertNotIn(pid, self.a.open)
        r, why = self.db.conn.execute("SELECT r, reden FROM arena_trades").fetchone()
        self.assertEqual(why, "doel")
        self.assertAlmostEqual(r, (o["tp"] + 0.05 - 4003.2 - 0.07) / o["stop"], places=3)

    def test_sell_stop_on_ask(self):
        pid = self.one_player({"voorwaarden": [["k1", "<", -0.5]], "richting": "SELL", "stop_pct": 0.0025,
                               "doel_x": 2.0, "max_min": 60})
        f = Feed()
        for s in range(0, 4 * 3600 + 120, 30):
            f.add(s, 4000.0)
        t = 4 * 3600 + 120
        self.a.step(T0, f, atr=2.0)
        f.add(t + 1, 3997.0)
        self.a.step(T0, f, atr=2.0)
        o = self.a.open[pid]
        self.assertAlmostEqual(o["px"], 3997.0)                       # instap op de BID
        f.add(t + 2, o["sl"] - 0.1, spread=0.2)                       # ask = sl + 0.1 → stop
        self.a.step(T0, f, atr=2.0)
        r, why = self.db.conn.execute("SELECT r, reden FROM arena_trades").fetchone()
        self.assertEqual(why, "stop")
        self.assertLess(r, -1.0)

    def test_no_reentry_while_condition_stays_true(self):
        pid = self.one_player({"voorwaarden": [["uur", "in", [0, 24]]], "richting": "BUY", "stop_pct": 0.005,
                               "doel_x": 3.0, "max_min": 1})
        f = Feed()
        for s in range(0, 4 * 3600 + 120, 30):
            f.add(s, 4000.0)
            self.a.step(T0, f, atr=2.0)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM arena_trades").fetchone()[0], 0)

    def test_candidate_frozen_then_judged_forward(self):
        pid = self.one_player(random_rule(random.Random(3)))
        self.db._x("UPDATE arena_spelers SET n=30, som_r=6.0 WHERE id=?", (pid,))
        self.a._check_candidate(pid)
        self.assertEqual(self.a.players[pid]["status"], "kandidaat")
        self.assertIn("KANDIDAAT", self.tg.sent[-1])
        self.db._x("UPDATE arena_spelers SET n_vooruit=30, som_vooruit=9.0, som2_vooruit=15 WHERE id=?", (pid,))
        self.a._check_candidate(pid)
        st = self.db.conn.execute("SELECT status FROM arena_spelers WHERE id=?", (pid,)).fetchone()[0]
        self.assertEqual(st, "geslaagd")
        self.assertIn("alleen met jouw akkoord", self.tg.sent[-1])

    def test_evolution_replaces_losers(self):
        ids = [p["id"] for p in self.a._fam_players("vrij")]
        for i, pid in enumerate(ids):
            self.db._x("UPDATE arena_spelers SET n=12, som_r=? WHERE id=?", (1.2 if i < 2 else -3.0, pid))
        self.a.last_evolve = (T0 - timedelta(hours=5)).isoformat()
        self.a._maybe_evolve(T0)
        rows = dict(self.db.conn.execute("SELECT status, COUNT(*) FROM arena_spelers WHERE familie='vrij' "
                                         "GROUP BY status").fetchall())
        self.assertGreaterEqual(rows.get("verdronken", 0), 1)
        self.assertEqual(rows["actief"], 6)

    def test_mutate_and_holds(self):
        rng = random.Random(5)
        r = random_rule(rng)
        for _ in range(50):
            r = mutate(r, rng)
            self.assertTrue(1 <= len(r["voorwaarden"]) <= 3)
        self.assertTrue(holds({"voorwaarden": [["uur", "in", [22, 3]]]}, {"uur": 1}))
        self.assertFalse(holds({"voorwaarden": [["uur", "in", [22, 3]]]}, {"uur": 10}))

    def test_status_for_dashboard(self):
        st = self.a.status(T0)
        self.assertEqual(st["spelers"], 6 + 4 * 8 + 5)               # 6 vrij + 4 tactiek-families × 8 + DAG (5 vast)
        json.dumps(st)


if __name__ == "__main__":
    unittest.main()
