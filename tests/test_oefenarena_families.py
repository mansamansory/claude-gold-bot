"""Oefenarena-families (eigenaar 15-12-2026 20:50): S1, G1, W3 en R oefenen als families van parametervarianten
op de live tickstroom. Papier; basis blijft altijd; eerlijk oordeel; nooit automatisch actief."""
import json
import random
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.livefeed import LiveFeed
from core.models import Candle
from data.db import Database
from strategy import oefenarena as oa
from strategy.oefenarena import Arena, describe, family_seeds, mutate, mutate_family, regime_series
from strategy.regime_r import BEAR, BULL
from tests.test_core import FakeTG

UTC = timezone.utc


def ms(dt):
    return int(dt.timestamp() * 1000)


class Feed(LiveFeed):
    def __init__(self):
        super().__init__()
        self.src = 0

    def at(self, dt, bid, spread=0.2):
        self.src += 1
        self.ingest([(ms(dt), bid, bid + spread, self.src)])


def h1_flat(end_open, n=20, rng=2.0, px=4000.0):
    """n afgeronde H1-candles met range `rng` (ATR = rng), laatste opent op end_open."""
    return [Candle(end_open - timedelta(hours=n - 1 - i), px, px + rng / 2, px - rng / 2, px) for i in range(n)]


def h1_series(closes, last_open):
    n = len(closes)
    return [Candle(last_open - timedelta(hours=n - 1 - i), c, c + 0.5, c - 0.5, c) for i, c in enumerate(closes)]


def flip_closes(to_bull=True):
    """Koersreeks met een regime-omslag (EMA50/200) precies op de laatste candle."""
    closes = [4000.0 - (1 if to_bull else -1) * i * 1.0 for i in range(300)]
    k = 0
    while True:
        k += 1
        closes.append(closes[-1] + (1 if to_bull else -1) * 6.0)
        rg = regime_series(h1_series(closes, datetime(2026, 1, 1, tzinfo=UTC)), 50, 200)
        if rg[-1] == (BULL if to_bull else BEAR) and rg[-2] == (BEAR if to_bull else BULL):
            return closes
        assert k < 500


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.tg = FakeTG()
        self.a = Arena(self.db, self.tg, {"spelers": 4, "evolutie_uren": 4}, seed=1,
                       strategy_cfg={"g1_sl_pct": 0.6, "w3_sl_pct": 0.6, "g1w3_reward_risk": 2.0,
                                     "r_sl_atr_mult": 1.5, "r_sl_cap_pct": 0.6, "r_reward_risk": 2.0, "r_max_hours": 48})

    def only(self, rule, fam, basis=False):
        self.a.players.clear()
        return self.a._born(rule, None, familie=fam, basis=basis)

    def trades(self):
        return self.db.conn.execute("SELECT side, open_px, sl, tp, close_px, r, reden FROM arena_trades").fetchall()


class SeedTest(Base):
    def test_seeds_come_from_code_and_config(self):
        s = family_seeds({"g1_sl_pct": 0.8, "w3_sl_pct": 0.5, "g1w3_reward_risk": 3.0, "r_sl_atr_mult": 1.2,
                          "r_sl_cap_pct": 0.7, "r_reward_risk": 2.5, "r_max_hours": 24})
        self.assertEqual((s["S1"]["in_min"], s["S1"]["venster_min"], s["S1"]["duur_min"]), (90, 15, 149))
        self.assertEqual((s["S1"]["klok"], s["S1"]["richting"], s["S1"]["stop_atr"], s["S1"]["doel_x"]),
                         ("server", "BUY", 1.5, 0.0))
        self.assertEqual((s["G1"]["dagen"], s["G1"]["in_min"], s["G1"]["richting"]), ([4], 840, "BUY"))
        self.assertEqual(s["G1"]["duur_min"], 3150)                   # vr 14:00 → zo 18:30 NY
        self.assertAlmostEqual(s["G1"]["stop_pct"], 0.008)
        self.assertEqual(s["G1"]["doel_x"], 3.0)
        self.assertEqual((s["W3"]["dagen"], s["W3"]["in_min"], s["W3"]["richting"]), ([6], 1111, "SELL"))
        self.assertEqual(s["W3"]["duur_min"], 1339)                   # zo 18:31 → ma 16:50 NY
        self.assertAlmostEqual(s["W3"]["stop_pct"], 0.005)
        self.assertEqual((s["R"]["ema_snel"], s["R"]["ema_traag"], s["R"]["stop_atr"], s["R"]["max_uur"]), (50, 200, 1.2, 24))
        self.assertAlmostEqual(s["R"]["cap_pct"], 0.007)
        self.assertEqual(s["R"]["doel_x"], 2.5)
        d = family_seeds({})                                          # standaardwaarden van de echte klassen
        self.assertAlmostEqual(d["G1"]["stop_pct"], 0.006)
        self.assertEqual(d["R"]["stop_atr"], 1.5)

    def test_families_seeded_with_basis_and_mirror(self):
        for fam in oa.FAMILIES:
            if fam in oa.VASTE_FAMILIES:                              # DAG: 5 vaste varianten (test_daghandel)
                continue
            ps = self.a._fam_players(fam)
            self.assertEqual(len(ps), 8)
            basis = [p for p in ps if p["basis"]]
            self.assertEqual(len(basis), 1)
            self.assertEqual(basis[0]["regel"], self.a.seeds[fam])
            self.assertTrue(any(p["regel"]["richting"] != basis[0]["regel"]["richting"] for p in ps))
            for p in ps:
                self.assertEqual(p["regel"]["familie"], fam)
        self.assertEqual(len(self.a._fam_players("vrij")), 4)
        b = Arena(self.db, self.tg, {"spelers": 4}, seed=9)            # herstart: niets dubbel
        self.assertEqual(len(b.players), len(self.a.players))

    def test_migration_of_old_database(self):
        path = Path(self.tmp.name) / "oud.sqlite"
        con = sqlite3.connect(path)
        con.execute(oa.SCHEMA[0].replace("CREATE TABLE IF NOT EXISTS", "CREATE TABLE"))
        con.execute("INSERT INTO arena_spelers(gen, regel, status) VALUES(1, ?, 'actief')",
                    (json.dumps(oa.random_rule(random.Random(1))),))
        con.commit()
        con.close()
        db = Database(path)
        a = Arena(db, self.tg, {"spelers": 1}, seed=1)
        self.assertEqual(db.conn.execute("SELECT familie, basis FROM arena_spelers WHERE id=1").fetchone(), ("vrij", 0))
        self.assertEqual(len(a._fam_players("vrij")), 1)              # oude speler blijft, geen nieuwe vrije
        self.assertEqual(len(a._fam_players("S1")), 8)

    def test_mutate_family_stays_in_family(self):
        rng = random.Random(4)
        for fam, seed in self.a.seeds.items():
            r = seed
            for _ in range(200):
                r = mutate(r, rng)
                self.assertEqual((r["familie"], r["soort"]), (seed["familie"], seed["soort"]))
                if r["soort"] == "tijd":
                    self.assertTrue(0 <= r["in_min"] <= 1440 - r["venster_min"])
                    self.assertGreaterEqual(r["duur_min"], 15)
                    self.assertEqual(r["dagen"], seed["dagen"])
                else:
                    self.assertLess(r["ema_snel"], r["ema_traag"])
                self.assertIsInstance(describe(r), str)
            self.assertEqual(self.a.seeds[fam], seed)                   # origineel niet aangetast

    def test_describe(self):
        self.assertIn("S1 BUY ma-vr 01:30 server-tijd", describe(self.a.seeds["S1"]))
        self.assertIn("geen doel", describe(self.a.seeds["S1"]))
        self.assertIn("G1 BUY vr 14:00 NY", describe(self.a.seeds["G1"]))
        self.assertIn("EMA50/200", describe(self.a.seeds["R"]))


class TimeFamilyTest(Base):
    FRI = datetime(2026, 12, 18, 19, 0, 5, tzinfo=UTC)               # vr 14:00:05 NY (EST)

    def test_g1_basis_enters_at_window_and_exits_sunday_by_time(self):
        pid = self.only(self.a.seeds["G1"], "G1", basis=True)
        f = Feed()
        f.at(self.FRI - timedelta(minutes=10), 4000.0)
        self.a.step(self.FRI - timedelta(minutes=10), f, 2.0)
        self.assertNotIn(pid, self.a.open)                            # vóór het venster
        f.at(self.FRI, 4000.0)
        self.a.step(self.FRI, f, 2.0)
        o = self.a.open[pid]
        self.assertAlmostEqual(o["px"], 4000.2)                       # BUY op de ask
        self.assertAlmostEqual(o["stop"], round(4000.2 * 0.006, 2))
        self.assertAlmostEqual(o["tp"], round(4000.2 + 2 * o["stop"], 2))
        self.assertEqual(o["tmax"], ms(datetime(2026, 12, 20, 23, 30, tzinfo=UTC)))   # zo 18:30 NY
        f.at(self.FRI + timedelta(minutes=1), 4001.0)                 # zelfde venster: geen tweede instap
        self.a.step(self.FRI + timedelta(minutes=1), f, 2.0)
        self.assertEqual(len(self.trades()), 1)
        sun = datetime(2026, 12, 20, 23, 1, tzinfo=UTC)               # heropening: nog binnen de duur
        f.at(sun, 4010.0)
        self.a.step(sun, f, 2.0)
        self.assertIn(pid, self.a.open)
        f.at(sun + timedelta(minutes=30), 4012.0)
        self.a.step(sun + timedelta(minutes=30), f, 2.0)
        self.assertNotIn(pid, self.a.open)
        side, opx, sl, tp, cpx, r, why = self.trades()[0]
        self.assertEqual(why, "tijd")
        self.assertAlmostEqual(r, (4012.0 - 4000.2 - 0.07) / o["stop"], places=3)
        n, som = self.db.conn.execute("SELECT n, som_r FROM arena_spelers WHERE id=?", (pid,)).fetchone()
        self.assertEqual(n, 1)

    def test_w3_mirror_and_stop(self):
        rule = dict(self.a.seeds["W3"], richting="BUY")
        pid = self.only(rule, "W3")
        sun = datetime(2026, 12, 20, 23, 31, 10, tzinfo=UTC)          # zo 18:31 NY
        f = Feed()
        f.at(sun, 4000.0)
        self.a.step(sun, f, 2.0)
        o = self.a.open[pid]
        self.assertEqual(o["side"], "BUY")
        self.assertEqual(o["tmax"], ms(datetime(2026, 12, 21, 21, 50, tzinfo=UTC)))   # ma 16:50 NY
        f.at(sun + timedelta(minutes=5), o["sl"] - 0.5)
        self.a.step(sun + timedelta(minutes=5), f, 2.0)
        self.assertEqual(self.trades()[0][6], "stop")

    def test_no_entry_on_stale_tick_or_wrong_day(self):
        pid = self.only(self.a.seeds["G1"], "G1")
        f = Feed()
        f.at(self.FRI - timedelta(minutes=20), 4000.0)                # laatste tick 20 min oud
        self.a.step(self.FRI, f, 2.0)
        self.assertNotIn(pid, self.a.open)
        thu = self.FRI - timedelta(days=1)
        f.at(thu, 4000.0)
        self.a.step(thu, f, 2.0)
        self.assertNotIn(pid, self.a.open)
        self.assertEqual(self.trades(), [])

    def test_s1_server_clock_needs_h1_atr(self):
        pid = self.only(self.a.seeds["S1"], "S1", basis=True)
        t = datetime(2026, 12, 14, 23, 30, 20, tzinfo=UTC)            # di 01:30 server (UTC+2 in december)
        f = Feed()
        f.at(t, 4000.0)
        self.a.step(t, f, 2.0)                                        # geen H1 → geen ATR → nog geen instap
        self.assertNotIn(pid, self.a.open)
        h1 = h1_flat(datetime(2026, 12, 14, 22, 0, tzinfo=UTC), rng=2.0)
        f.at(t + timedelta(minutes=1), 4000.0)
        self.a.step(t + timedelta(minutes=1), f, 2.0, h1)
        o = self.a.open[pid]
        self.assertAlmostEqual(o["stop"], 3.0)                        # 1,5 × ATR(2,0)
        self.assertIsNone(o["tp"])                                    # S1 heeft geen doel
        self.assertEqual(o["tmax"], ms(datetime(2026, 12, 15, 1, 59, tzinfo=UTC)))    # 03:59 server
        f.at(datetime(2026, 12, 15, 1, 59, 30, tzinfo=UTC), 4100.0)  # ver boven: geen 'doel', wel tijd
        self.a.step(datetime(2026, 12, 15, 1, 59, 30, tzinfo=UTC), f, 2.0, h1)
        self.assertEqual(self.trades()[0][6], "tijd")

    def test_s1_not_on_saturday_server(self):
        pid = self.only(self.a.seeds["S1"], "S1")
        t = datetime(2026, 12, 18, 23, 30, 20, tzinfo=UTC)            # za 01:30 server
        f = Feed()
        f.at(t, 4000.0)
        self.a.step(t, f, 2.0, h1_flat(t - timedelta(hours=2)))
        self.assertNotIn(pid, self.a.open)


class RFamilyTest(Base):
    def setUp(self):
        super().setUp()
        self.last_open = datetime(2026, 12, 15, 14, 0, tzinfo=UTC)    # slot 15:00 UTC = 10:00 NY dinsdag
        self.closes = flip_closes(True)
        self.h1 = h1_series(self.closes, self.last_open)

    def test_r_basis_buys_on_bull_flip_and_mirror_sells(self):
        pid = self.only(self.a.seeds["R"], "R", basis=True)
        mid = self.a._born(dict(self.a.seeds["R"], richting="tegen"), None, familie="R")
        now = datetime(2026, 12, 15, 15, 1, tzinfo=UTC)
        f = Feed()
        f.at(now, 4100.0)
        self.a.step(now, f, 2.0, self.h1)
        self.assertEqual(self.a.open[pid]["side"], "BUY")
        self.assertEqual(self.a.open[mid]["side"], "SELL")
        o = self.a.open[pid]
        self.assertLessEqual(o["stop"], round(0.006 * o["px"], 2) + 0.01)
        self.assertEqual(o["tmax"], ms(now + timedelta(hours=48)))
        f.at(now + timedelta(seconds=30), 4100.0)                     # zelfde slot: niet opnieuw
        self.a.step(now + timedelta(seconds=30), f, 2.0, self.h1)
        self.assertEqual(len(self.trades()), 2)

    def test_r_exit_on_next_flip(self):
        pid = self.only(self.a.seeds["R"], "R", basis=True)
        now = datetime(2026, 12, 15, 15, 1, tzinfo=UTC)
        f = Feed()
        f.at(now, 4100.0, spread=0.1)
        self.a.step(now, f, 2.0, self.h1)
        self.assertIn(pid, self.a.open)
        self.a.open[pid]["sl"], self.a.open[pid]["tp"] = 0.0, None    # alleen de omslag-uitstap testen
        down = list(self.closes)
        while regime_series(h1_series(down, self.last_open), 50, 200)[-1] != BEAR:
            down.append(down[-1] - 8.0)
        h1b = h1_series(down, self.last_open + timedelta(hours=len(down) - len(self.closes)))
        later = h1b[-1].open_utc + timedelta(hours=1, minutes=1)
        f.at(later, 4050.0, spread=0.1)
        self.a.step(later, f, 2.0, h1b)
        self.assertNotIn(pid, self.a.open)
        self.assertEqual(self.trades()[0][6], "omslag")

    def test_r_no_entry_late_or_in_ny_break_or_without_h1(self):
        pid = self.only(self.a.seeds["R"], "R")
        f = Feed()
        late = datetime(2026, 12, 15, 15, 7, tzinfo=UTC)              # > 5 min na het slot
        f.at(late, 4100.0)
        self.a.step(late, f, 2.0, self.h1)
        self.a.step(late, f, 2.0, None)
        self.a.step(late, f, 2.0, self.h1[-100:])                     # te weinig candles voor EMA200
        self.assertNotIn(pid, self.a.open)
        brk = h1_series(self.closes, datetime(2026, 12, 15, 21, 0, tzinfo=UTC))   # slot 22:00 UTC = 17:00 NY
        t = datetime(2026, 12, 15, 22, 1, tzinfo=UTC)
        f.at(t, 4100.0)
        self.a.step(t, f, 2.0, brk)
        self.assertNotIn(pid, self.a.open)

    def test_r_friday_exit_cap(self):
        pid = self.only(self.a.seeds["R"], "R")
        h1 = h1_series(self.closes, datetime(2026, 12, 18, 14, 0, tzinfo=UTC))   # vr 10:00 NY slot
        now = datetime(2026, 12, 18, 15, 2, tzinfo=UTC)
        f = Feed()
        f.at(now, 4100.0)
        self.a.step(now, f, 2.0, h1)
        self.assertEqual(self.a.open[pid]["tmax"], ms(datetime(2026, 12, 18, 21, 30, tzinfo=UTC)))   # vr 16:30 NY


class FairnessEvolutionTest(Base):
    def test_basis_never_candidate_variant_frozen_and_forward(self):
        b = next(p["id"] for p in self.a._fam_players("G1") if p["basis"])
        v = next(p["id"] for p in self.a._fam_players("G1") if not p["basis"])
        for pid in (b, v):
            self.db._x("UPDATE arena_spelers SET n=30, som_r=6.0 WHERE id=?", (pid,))
            self.a._check_candidate(pid)
        self.assertEqual(self.a.players[b]["status"], "actief")
        self.assertEqual(self.a.players[v]["status"], "kandidaat")
        self.assertIn("familie G1", self.tg.sent[-1])
        frozen = json.dumps(self.a.players[v]["regel"])
        self.a.last_evolve = "2026-12-15T00:00:00+00:00"
        self.a._maybe_evolve(datetime(2026, 12, 15, 12, tzinfo=UTC))
        self.assertEqual(json.dumps(self.a.players[v]["regel"]), frozen)  # bevroren: regel verandert nooit
        # vooruit-trades: na 30 positief → geslaagd, maar NIET actief/automatisch
        self.db._x("UPDATE arena_spelers SET n_vooruit=30, som_vooruit=9.0, som2_vooruit=15 WHERE id=?", (v,))
        self.a._check_candidate(v)
        self.assertEqual(self.db.conn.execute("SELECT status FROM arena_spelers WHERE id=?", (v,)).fetchone()[0], "geslaagd")
        self.assertIn("alleen met jouw akkoord", self.tg.sent[-1])

    def test_candidate_trades_are_forward(self):
        pid = self.only(self.a.seeds["G1"], "G1")
        self.a.players[pid]["status"] = "kandidaat"
        f = Feed()
        t = datetime(2026, 12, 18, 19, 0, 5, tzinfo=UTC)
        f.at(t, 4000.0)
        self.a.step(t, f, 2.0)
        self.assertEqual(self.a.open[pid]["fwd"], 1)

    def test_family_evolution_replaces_weak_variant_keeps_basis(self):
        ps = self.a._fam_players("W3")
        basis = next(p["id"] for p in ps if p["basis"])
        others = [p["id"] for p in ps if not p["basis"]]
        self.db._x("UPDATE arena_spelers SET n=20, som_r=-10 WHERE id=?", (basis,))   # basis slecht: blijft toch
        self.db._x("UPDATE arena_spelers SET n=10, som_r=-4 WHERE id=?", (others[0],))
        self.db._x("UPDATE arena_spelers SET n=10, som_r=3 WHERE id=?", (others[1],))
        self.db._x("UPDATE arena_spelers SET n=3, som_r=-3 WHERE id=?", (others[2],))  # te weinig trades: blijft
        self.a.last_evolve = "2026-12-15T00:00:00+00:00"
        self.a._maybe_evolve(datetime(2026, 12, 15, 12, tzinfo=UTC))
        st = dict(self.db.conn.execute("SELECT id, status FROM arena_spelers WHERE familie='W3'").fetchall())
        self.assertEqual(st[others[0]], "verdronken")
        self.assertEqual(st[basis], "actief")
        self.assertEqual(st[others[2]], "actief")
        self.assertEqual(len(self.a._fam_players("W3")), 8)
        child = self.db.conn.execute("SELECT ouder, regel FROM arena_spelers WHERE familie='W3' ORDER BY id DESC "
                                     "LIMIT 1").fetchone()
        self.assertEqual(child[0], others[1])                         # kind van de beste variant
        self.assertEqual(json.loads(child[1])["familie"], "W3")
        for fam in ("S1", "G1", "R"):
            self.assertEqual(len(self.a._fam_players(fam)), 8)

    def test_status_families_beste_vs_basis(self):
        ps = self.a._fam_players("S1")
        b = next(p["id"] for p in ps if p["basis"])
        v = [p["id"] for p in ps if not p["basis"]]
        self.db._x("UPDATE arena_spelers SET n=5, som_r=0.5 WHERE id=?", (b,))
        self.db._x("UPDATE arena_spelers SET n=4, som_r=2.0 WHERE id=?", (v[0],))
        self.db._x("UPDATE arena_spelers SET n=2, som_r=9.0 WHERE id=?", (v[1],))   # < 3 trades: telt niet als beste
        st = self.a.status(datetime(2026, 12, 15, 12, tzinfo=UTC))
        json.dumps(st)
        s1 = st["families"]["S1"]
        self.assertEqual(s1["basis"]["gem_r"], 0.1)
        self.assertEqual(s1["beste"]["id"], v[0])
        self.assertAlmostEqual(s1["beste"]["vs_basis"], 0.4)
        self.assertIsNone(st["families"]["G1"]["beste"])
        line = oa._fam_line("S1", s1)
        self.assertIn("vs basis", line)

    def test_daily_report_mentions_families(self):
        self.a._maybe_report(datetime(2026, 12, 15, 21, 0, tzinfo=UTC))
        self.assertIn("Tactiek-families", self.tg.sent[-1])


class RobustnessTest(Base):
    def test_full_population_step_with_history_and_h1(self):
        f = Feed()
        t0 = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
        h1 = h1_series(flip_closes(True), datetime(2026, 12, 15, 13, 0, tzinfo=UTC))
        rng = random.Random(2)
        px = 4000.0
        for s in range(0, 4 * 3600 + 600, 20):
            px += rng.gauss(0, 0.4)
            f.at(t0 + timedelta(seconds=s), px)
            if s % 60 == 0:
                self.a.step(t0 + timedelta(seconds=s), f, 2.0, h1)
        json.dumps(self.a.status(t0 + timedelta(hours=5)))

    def test_family_errors_never_break_step(self):
        def boom(*a, **k):
            raise RuntimeError("test")
        self.a._step_time = boom
        self.a._step_r = boom
        f = Feed()
        t = datetime(2026, 12, 18, 19, 0, 5, tzinfo=UTC)
        f.at(t, 4000.0)
        with self.assertLogs("cgb.arena", "ERROR"):
            self.a.step(t, f, 2.0, None)                              # geen uitzondering naar de engine, wel gelogd

    def test_paper_only_no_broker_access(self):
        src = Path(oa.__file__).read_text(encoding="utf-8")
        for bad in ("order_send", "place_order", "broker."):
            self.assertNotIn(bad, src)


if __name__ == "__main__":
    unittest.main()
