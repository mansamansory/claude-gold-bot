"""Poot DAG — daghandel (opdracht eigenaar 16-12-2026): één trendpositie per handelsdag, vast 0,01 lot, stop = €25
incl. kosten, meeloopstop vanaf +€25, uit 16:50 NY, blokkade bij −€50 opgeteld tot /dag_vrijgeven."""
import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core.config import DAG_VARIANTEN, ROOT, validate
from core.engine import Engine
from core.livefeed import LiveFeed
from core.models import BUY, CLOSE, HOLD, SELL, Candle, ClosedTrade, Position, Signal, SymbolSpec
from core.timeutil import NY_TZ
from data.db import Database
from mt5.sim_adapter import SimBroker
from risk.risk_manager import RiskManager
from strategy import daghandel as D
from strategy import oefenarena as oa
from strategy.daghandel import DagLeg
from strategy.multi_leg import MultiLegStrategy
from strategy.oefenarena import Arena
from strategy.winstbescherming import ProfitGuard
from strategy.winststop import ProfitLock
from tests.test_core import FakeTG, market

UTC = timezone.utc
CFG = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
SPEC = SymbolSpec("XAUUSD", 2, 0.01, 0.01, 1.0, 100.0, 0.01, 100, 0.01, 0, 0)
DCFG = {"enabled": True, "instap": "newyork", "volume_lot": 0.01, "max_dagverlies_eur": 25.0, "blokkade_eur": 50.0,
        "meeloop_vanaf_eur": 25.0, "eurusd_fallback": 1.05}


def ny(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=NY_TZ).astimezone(UTC)


def d1_series(day: date, n=80, up=True, last_close=None):
    """n D1-candles (NY-dagen 17:00→17:00); de laatste sluit op handelsdag `day − 1` om 17:00 NY."""
    out = []
    for i in range(n):
        o = datetime.combine(day - timedelta(days=n - i + 1), datetime.min.time().replace(hour=17), tzinfo=NY_TZ)
        c = 4000 + (i * 5 if up else -i * 5)
        out.append(Candle(o.astimezone(UTC), c, c + 2, c - 2, c))
    if last_close is not None:
        x = out[-1]
        out[-1] = Candle(x.open_utc, x.open, x.high, min(x.low, last_close), last_close)
    return out


def bar(now_utc, px):
    """Laatste afgeronde M1-candle zodat 'nu' (open + 1 min) = now_utc."""
    return [Candle(now_utc - timedelta(minutes=1), px, px, px, px)]


def leg(variant="newyork", **kw):
    db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
    return DagLeg({**DCFG, "instap": variant, **kw}, db, FakeTG())


class TimeTest(unittest.TestCase):
    def test_trading_day_and_weekend(self):
        self.assertEqual(D.trading_day(ny(2026, 12, 16, 9, 30)), date(2026, 12, 16))     # wo
        self.assertEqual(D.trading_day(ny(2026, 12, 16, 18, 5)), date(2026, 12, 17))     # avond → do
        self.assertEqual(D.trading_day(ny(2026, 12, 20, 18, 5)), date(2026, 12, 21))     # zo-avond → ma
        self.assertIsNone(D.trading_day(ny(2026, 12, 18, 18, 5)))                        # vr-avond → za
        self.assertIsNone(D.trading_day(ny(2026, 12, 19, 12, 0)))                        # zaterdag

    def test_entry_times_per_variant_with_dst(self):
        winter, summer = date(2026, 12, 16), date(2026, 7, 15)
        exp = {"open": (18, 5), "londen": (3, 0), "newyork": (9, 30), "londen_azie": (3, 0), "newyork_nacht": (9, 30)}
        for v, (hh, mm) in exp.items():
            for day in (winter, summer):
                t = D.entry_utc(day, v).astimezone(NY_TZ)
                self.assertEqual((t.hour, t.minute), (hh, mm), v)
                self.assertEqual(t.date(), day - timedelta(days=1) if v == "open" else day, v)
        # NY-tijd: 09:30 NY = 14:30 UTC in de winter, 13:30 UTC in de zomer
        self.assertEqual(D.entry_utc(winter, "newyork"), datetime(2026, 12, 16, 14, 30, tzinfo=UTC))
        self.assertEqual(D.entry_utc(summer, "newyork"), datetime(2026, 7, 15, 13, 30, tzinfo=UTC))
        self.assertEqual(D.exit_utc(winter), datetime(2026, 12, 16, 21, 50, tzinfo=UTC))
        self.assertEqual(D.exit_utc(summer), datetime(2026, 7, 15, 20, 50, tzinfo=UTC))
        self.assertEqual(D.entry_utc(date(2026, 12, 21), "open"), ny(2026, 12, 20, 18, 5))   # maandag: zondag-avond
        self.assertEqual(tuple(D.VARIANTEN), DAG_VARIANTEN)

    def test_entry_signal_follows_dst(self):
        for day in (date(2026, 12, 16), date(2026, 7, 15)):
            L = leg()
            d1 = d1_series(day)
            ent = D.entry_utc(day, "newyork")
            self.assertEqual(L.evaluate(bar(ent - timedelta(minutes=1), 4500), [], d1).action, HOLD)
            s = L.evaluate(bar(ent, 4500), [], d1)
            self.assertEqual(s.action, BUY, day)
            self.assertEqual(s.meta["leg"], "DAG")
            self.assertEqual(s.tp, 0.0)


class TrendTest(unittest.TestCase):
    def test_trend_uses_closed_d1_only(self):
        day = date(2026, 12, 16)
        now = D.entry_utc(day, "newyork")
        d1 = d1_series(day)
        self.assertEqual(D.trend(d1, now), 1)
        # een nog LOPENDE D1-candle (opent 15-12 17:00 NY, sluit 16-12 17:00 NY) met een crash telt niet mee
        running = Candle(ny(2026, 12, 15, 17, 0), 4400, 4400, 3000, 3000)
        self.assertEqual(D.trend(d1 + [running], now), 1)
        self.assertNotEqual(D.trend(d1 + [running], ny(2026, 12, 16, 17, 0)), 1)       # pas na het slot wel
        self.assertEqual(D.trend(d1_series(day, up=False), now), -1)
        self.assertEqual(D.trend(d1[:30], now), 0)                                       # te weinig historie
        flat = d1_series(day, last_close=d1[-1].close - 60)                              # slot onder EMA20
        self.assertEqual(D.trend(flat, now), 0)

    def test_no_trend_no_trade_and_sell(self):
        day = date(2026, 12, 16)
        ent = D.entry_utc(day, "newyork")
        self.assertEqual(leg().evaluate(bar(ent, 4000), [], d1_series(day)[:20]).action, HOLD)
        s = leg().evaluate(bar(ent, 3600), [], d1_series(day, up=False))
        self.assertEqual(s.action, SELL)
        self.assertGreater(s.sl, 3600)

    def test_confirmation_variants(self):
        day = date(2026, 12, 16)
        d1 = d1_series(day)
        start = D.day_start_utc(day)
        h1 = [Candle(start + timedelta(hours=i), 4400, 4401, 4399, 4400) for i in range(12)]
        ent = D.entry_utc(day, "londen_azie")
        self.assertEqual(leg("londen_azie").evaluate(bar(ent, 4410), h1, d1).action, BUY)    # 18:00→03:00 omhoog
        self.assertEqual(leg("londen_azie").evaluate(bar(ent, 4390), h1, d1).action, HOLD)   # tegen de trend
        self.assertEqual(leg("londen_azie").evaluate(bar(ent, 4410), [], d1).action, HOLD)   # geen data
        ent2 = D.entry_utc(day, "newyork_nacht")
        h1b = h1 + [Candle(start + timedelta(hours=i), 4400, 4401, 4399, 4400) for i in range(12, 16)]
        self.assertEqual(leg("newyork_nacht").evaluate(bar(ent2, 4420), h1b, d1).action, BUY)
        self.assertEqual(leg("newyork_nacht").evaluate(bar(ent2, 4380), h1b, d1).action, HOLD)


class OnePerDayExitTest(unittest.TestCase):
    def test_one_trade_per_day_also_after_restart(self):
        day = date(2026, 12, 16)
        d1, ent = d1_series(day), D.entry_utc(day, "newyork")
        L = leg()
        s = L.evaluate(bar(ent, 4500), [], d1)
        self.assertEqual(s.action, BUY)
        self.assertEqual(L.evaluate(bar(ent + timedelta(minutes=2), 4500), [], d1).action, HOLD)
        L.release(s)                                                   # vóór verzending tegengehouden → herkansing
        self.assertEqual(L.evaluate(bar(ent + timedelta(minutes=3), 4500), [], d1).action, BUY)
        L.db._x("INSERT INTO orders(client_id, ts_utc, side, volume, sl, tp, status) VALUES(?,?,?,?,?,?,?)",
                ("CGB-DAG-abc", (ent + timedelta(minutes=3)).isoformat(), BUY, 0.01, 4474, 0, "FILLED"))
        L2 = DagLeg({**DCFG}, L.db)                                     # herstart: geheugen weg, orders-tabel blijft
        self.assertEqual(L2.evaluate(bar(ent + timedelta(minutes=4), 4500), [], d1).action, HOLD)
        self.assertTrue(L2.traded_on(day))
        self.assertFalse(L2.traded_on(day + timedelta(days=1)))
        self.assertEqual(L.evaluate(bar(ent + timedelta(minutes=20), 4500), [], d1).action, HOLD)   # venster voorbij

    def test_daily_loss_cap(self):
        day = date(2026, 12, 16)
        L = leg()
        L.record_close(1, -25.0, ny(2026, 12, 16, 4, 0))
        self.assertEqual(L.day_result(day), -25.0)
        s = L.evaluate(bar(D.entry_utc(day, "newyork"), 4500), [], d1_series(day))
        self.assertEqual(s.action, HOLD)
        self.assertIn("dagverlies", s.reason)

    def test_exit_at_1650_ny(self):
        L = leg()
        p = Position(7, BUY, 0.01, 4500, 4474, 0.0, 1, "CGB-DAG-x", 0.0, ny(2026, 12, 16, 9, 30))
        self.assertEqual(L.evaluate(bar(ny(2026, 12, 16, 16, 49), 4500), [], [], p).action, HOLD)
        s = L.evaluate(bar(ny(2026, 12, 16, 16, 50), 4500), [], [], p)
        self.assertEqual((s.action, s.meta["leg"]), (CLOSE, "DAG"))
        self.assertEqual(L.evaluate(bar(ny(2026, 12, 17, 3, 0), 4500), [], [], p).action, CLOSE)  # bot stond uit
        p2 = replace(p, open_utc=ny(2026, 12, 15, 18, 5))               # 'open'-variant: avond ervoor
        self.assertEqual(L.evaluate(bar(ny(2026, 12, 15, 23, 0), 4500), [], [], p2).action, HOLD)
        self.assertEqual(L.evaluate(bar(ny(2026, 12, 16, 16, 50), 4500), [], [], p2).action, CLOSE)
        # geen instap meer na 16:50 NY (ook niet binnen een instapvenster)
        self.assertEqual(L.evaluate(bar(ny(2026, 12, 16, 16, 55), 4500), [], d1_series(date(2026, 12, 16))).action, HOLD)


class MoneyTest(unittest.TestCase):
    def test_stop_distance_from_25_eur_incl_costs(self):
        d = D.stop_distance(3650.0, 0.01, 0.20, SPEC, 1.05, 25.0)
        # €25 × 1,05 = $26,25; kosten 0,07 commissie + 0,20 spread × $1 per 1,00 → 25,98
        self.assertAlmostEqual(d, 25.98, places=2)
        loss = d * 1.0 + 0.07 + 0.20                                    # verlies in USD bij de stop
        self.assertLessEqual(loss / 1.05, 25.0 + 1e-9)
        self.assertAlmostEqual(D.stop_distance(1000.0, 0.01, 0.2, SPEC, 1.05, 25.0), 15.0)   # plafond 1,5%
        self.assertAlmostEqual(D.stop_distance(3650.0, 0.01, 0.2, SPEC, 1.0, 25.0), 24.73, places=2)
        self.assertEqual(D.eur_rate("EUR", 1.17, 1.05), 1.0)
        self.assertEqual(D.eur_rate("USD", None, 1.05), 1.05)
        self.assertEqual(D.eur_rate("USD", 1.17, 1.05), 1.17)


class TrailTest(unittest.TestCase):
    def pos(self, side=BUY, profit=0.0, sl=None, ticket=11):
        o = 4000.0
        sl = sl if sl is not None else (o - 25.0 if side == BUY else o + 25.0)
        return Position(ticket, side, 0.01, o, sl, 0.0, 1, "CGB-DAG-t", profit)

    def test_sl_unchanged_below_25(self):
        L = leg()
        orig = lambda p: 3975.0
        p = self.pos(profit=24.0 * 1.05 + 0.07 - 0.01)                  # net net onder €25
        self.assertEqual(L.trail_plan([p], NS(bid=4024.0, ask=4024.2), 1.05, SPEC, orig), [])
        self.assertEqual(L.trail_plan([self.pos(profit=-10)], NS(bid=3990.0, ask=3990.2), 1.05, SPEC, orig), [])

    def test_trailing_from_25_only_tightens(self):
        L = leg()
        orig = lambda p: 3975.0
        p = self.pos(profit=26.4)                                       # (26,4 − 0,07)/1,05 = €25,08
        out = L.trail_plan([p], NS(bid=4026.4, ask=4026.6), 1.05, SPEC, orig)
        self.assertEqual(len(out), 1)
        sl1 = out[0][1]
        self.assertAlmostEqual(sl1, 4001.4)                             # beste koers − originele afstand ≈ break-even
        self.assertGreaterEqual(sl1, p.price_open)
        p = replace(p, sl=sl1, profit=40.0)
        sl2 = L.trail_plan([p], NS(bid=4040.0, ask=4040.2), 1.05, SPEC, orig)[0][1]
        self.assertAlmostEqual(sl2, 4015.0)
        p = replace(p, sl=sl2, profit=5.0)                              # koers zakt terug (winst < €25): nooit terug
        self.assertEqual(L.trail_plan([p], NS(bid=4005.0, ask=4005.2), 1.05, SPEC, orig), [])
        p = replace(p, profit=30.0)                                     # onder de beste koers: stop blijft
        self.assertEqual(L.trail_plan([p], NS(bid=4030.0, ask=4030.2), 1.05, SPEC, orig), [])

    def test_sell_first_step_break_even(self):
        L = leg()
        p = self.pos(side=SELL, profit=26.4, ticket=12)
        sl = L.trail_plan([p], NS(bid=3973.4, ask=3973.6), 1.05, SPEC, lambda p: 4025.0)[0][1]
        self.assertAlmostEqual(sl, 3998.6)
        self.assertLessEqual(sl, p.price_open)

    def test_other_legs_ignored(self):
        L = leg()
        p = replace(self.pos(profit=99.0), comment="CGB-R-x")
        self.assertEqual(L.trail_plan([p], NS(bid=4050.0, ask=4050.2), 1.05, SPEC, lambda p: 3975.0), [])

    def test_winststop_and_winstbescherming_exclude_dag(self):
        db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
        lock = ProfitLock(db, {"enabled": True, "activeren_eur": 60, "vastzetten_eur": 50, "poten": None})
        p = Position(1, BUY, 0.12, 2000.0, 1990.0, 0.0, 1, "CGB-DAG-x", 200.0)
        self.assertEqual(lock.plan([p], NS(bid=2020, ask=2020.2), None, SPEC), [])
        self.assertEqual(len(lock.plan([replace(p, comment="CGB-R-x")], NS(bid=2020, ask=2020.2), None, SPEC)), 1)
        guard = ProfitGuard(db, {"enabled": True, "drempel_eur": 50})
        m1 = [Candle(datetime(2026, 12, 16, 14, 0, tzinfo=UTC), 2020, 2021, 2015, 2018),
              Candle(datetime(2026, 12, 16, 14, 1, tzinfo=UTC), 2018, 2019, 2010, 2011)]
        with mock.patch.object(ProfitGuard, "indicators", lambda *a: ["test"]):
            self.assertEqual(guard.check([replace(p, comment="CGB-DAG-x")], m1, [], None), [])
            self.assertEqual(len(guard.check([replace(p, comment="CGB-AI-x")], m1, [], None)), 1)


class BlockTest(unittest.TestCase):
    def test_block_at_minus_50_and_release(self):
        L = leg()
        L.record_close(1, -25.0, ny(2026, 12, 15, 10, 0))
        self.assertFalse(L.blocked())
        L.record_close(2, -25.0, ny(2026, 12, 16, 10, 0))
        L.record_close(2, -25.0, ny(2026, 12, 16, 10, 0))               # dubbel geboekt ticket telt één keer
        self.assertEqual(L.since_release(), -50.0)
        self.assertTrue(L.blocked())
        self.assertTrue(any("GEBLOKKEERD" in m for m in L.tg.sent))
        day = date(2026, 12, 17)
        s = L.evaluate(bar(D.entry_utc(day, "newyork"), 4500), [], d1_series(day))
        self.assertEqual(s.action, HOLD)
        self.assertIn("GEBLOKKEERD", s.reason)
        self.assertIn("Geblokkeerd: JA", L.status_text(ny(2026, 12, 17, 8, 0)))
        txt = L.unblock()
        self.assertIn("vrijgegeven", txt)
        self.assertFalse(L.blocked())
        self.assertEqual(L.since_release(), 0.0)
        L2 = DagLeg(DCFG, L.db)                                         # winst telt ook mee: +10 dan −55 → −45
        L2.record_close(3, 10.0, ny(2026, 12, 17, 10, 0))
        L2.record_close(4, -55.0, ny(2026, 12, 17, 11, 0))
        self.assertFalse(L2.blocked())
        L2.record_close(5, -5.0, ny(2026, 12, 17, 12, 0))
        self.assertTrue(L2.blocked())


class EngineTest(unittest.TestCase):
    def make(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["data"]["sessions_server_time"] = {d: [["00:00", "24:00"]] for d in market.DAYS}
        cfg["alerts"] = {"short_glitch_seconds": 0}
        cfg["ai_trader"].pop("enabled", None)                          # geen AI in deze test
        cfg["oefenarena"]["enabled"] = False
        cfg["daghandel"] = dict(DCFG)
        b = SimBroker()
        now = datetime.now(UTC).replace(second=0, microsecond=0)
        for tf, sec in (("M1", 60), ("M5", 300), ("M15", 900)):
            b.set_candles(tf, [Candle(now - timedelta(seconds=sec * k), 4000, 4001, 3999, 4000) for k in range(200, 0, -1)])
        b.set_tick(4000.0, 4000.2)
        e = Engine(cfg, b, Database(Path(tempfile.mkdtemp()) / "t.sqlite"), FakeTG(), MultiLegStrategy(cfg["strategy"]),
                   RiskManager(cfg["risk"]))
        e.strategy.g1w3.evaluate = lambda *a, **k: Signal(HOLD, "test")
        e.strategy.r.evaluate = lambda *a, **k: Signal(HOLD, "test", meta={"leg": "R"})
        self.assertIsNotNone(e.dag)
        self.assertIs(e.strategy.dag, e.dag)
        self.assertIsNone(e.ai)
        return e, b

    def dag_signal(self, side=BUY):
        return Signal(side, "DAG test", datetime.now(UTC), 4000.0, 3972.0, 0.0, {"leg": "DAG"})

    def test_order_fixed_volume_euro_stop_no_tp(self):
        e, b = self.make()
        self.assertTrue(e.startup())
        acc, ps = b.account(), b.positions(e.magic)
        e._handle_signal(self.dag_signal(), b.tick(), acc, ps, e._risk_ctx(acc, ps, b.tick(), "OPEN", datetime.now(UTC)))
        self.assertEqual(len(b.sent_orders), 1)
        o = b.sent_orders[0]
        self.assertEqual(o["volume"], 0.01)
        self.assertTrue(o["comment"].startswith("CGB-DAG-"))
        self.assertEqual(o["tp"], 0.0)
        dist = 4000.2 - o["sl"]
        self.assertAlmostEqual(dist, D.stop_distance(4000.2, 0.01, 0.2, b.spec, 1.05, 25.0), places=2)
        self.assertLessEqual((dist + 0.07 + 0.2) / 1.05, 25.0 + 1e-6)  # verlies bij de stop ≤ €25 incl. kosten
        self.assertEqual(set(e._legs(b.positions(e.magic))), {"DAG"})
        self.assertTrue(any("Take-profit: geen" in m for m in e.tg.sent))

    def test_normal_risk_checks_still_apply(self):
        e, b = self.make()
        e.startup()
        acc = b.account()
        b.set_tick(4000.0, 4001.0)                                     # spread 100 punten > limiet
        e._handle_signal(self.dag_signal(), b.tick(), acc, [], e._risk_ctx(acc, [], b.tick(), "OPEN", datetime.now(UTC)))
        e.paused = True
        b.set_tick(4000.0, 4000.2)
        e._handle_signal(self.dag_signal(), b.tick(), acc, [], e._risk_ctx(acc, [], b.tick(), "OPEN", datetime.now(UTC)))
        self.assertEqual(b.sent_orders, [])
        e.paused = False
        b.demo = False                                                 # live-blokkade
        e._handle_signal(self.dag_signal(), b.tick(), acc, [], e._risk_ctx(acc, [], b.tick(), "OPEN", datetime.now(UTC)))
        self.assertEqual(b.sent_orders, [])

    def test_trailing_in_step_and_winststop_untouched(self):
        e, b = self.make()
        e.startup()
        e.dag.evaluate = lambda *a, **k: Signal(HOLD, "test", meta={"leg": "DAG"})
        b._pos[5] = Position(5, BUY, 0.01, 4000.0, 3975.0, 0.0, e.magic, "CGB-DAG-abc", 10.0)
        e.known_tickets.add(5)
        e.db.order_intent("CGB-DAG-abc", BUY, 0.01, 3975.0, 0.0)
        e.step()
        self.assertEqual(b.positions(e.magic)[0].sl, 3975.0)           # onder +€25: stop blijft
        b._pos[5] = replace(b._pos[5], profit=300.0)                    # ver boven de winststop-drempel (€60)
        b.set_tick(4300.0, 4300.2)
        e.last_eval_candle = None
        e.step()
        self.assertAlmostEqual(b.positions(e.magic)[0].sl, 4275.0)      # alleen de DAG-regel (beste − 25)
        self.assertFalse(e.db.conn.execute("SELECT COUNT(*) FROM events WHERE kind='WINSTSTOP'").fetchone()[0])
        self.assertTrue(e.db.conn.execute("SELECT COUNT(*) FROM events WHERE kind='DAG_MEELOOP'").fetchone()[0])

    def test_close_records_euro_result_block_and_commands(self):
        e, b = self.make()
        e.startup()
        for i, px in enumerate((3974.0, 3974.0), start=1):
            e.db.order_intent(f"CGB-DAG-{i:03d}", BUY, 0.01, 3974.0, 0.0)
            e.db.order_update(f"CGB-DAG-{i:03d}", "FILLED", 100 + i, 4000.0)
            b._closed[100 + i] = ClosedTrade(100 + i, BUY, 0.01, 4000.0, px, -26.0, 0.0, -0.25, datetime.now(UTC), "SL")
            e._record_close(b._closed[100 + i])
        self.assertAlmostEqual(e.dag.since_release(), round(2 * -26.25 / 1.05, 2), places=2)
        self.assertTrue(e.dag.blocked())
        self.assertTrue(any("DAGHANDEL GEBLOKKEERD" in m for m in e.tg.sent))
        self.assertIn("Geblokkeerd: JA", e.handle_command("/dag"))
        e.tg.commands.put("/dag_vrijgeven")                            # via de Telegram-wachtrij (alleen eigenaar)
        e._process_commands()
        self.assertFalse(e.dag.blocked())
        self.assertIn("vrijgegeven", e.tg.sent[-1])
        from core import evidence
        self.assertIn("DAG", evidence.bot_trades(e.db.conn))
        self.assertIn("Bot DAG", evidence.report(e.db.conn))

    def test_config_validation(self):
        validate(json.loads(json.dumps(CFG)))
        self.assertEqual(CFG["daghandel"]["volume_lot"], 0.01)
        self.assertIn(CFG["daghandel"]["instap"], DAG_VARIANTEN)
        for k, v in (("instap", "middag"), ("volume_lot", 0.2), ("volume_lot", 0.005), ("max_dagverlies_eur", 30),
                     ("blokkade_eur", 60), ("eurusd_fallback", 3)):
            bad = json.loads(json.dumps(CFG))
            bad["daghandel"][k] = v
            with self.assertRaises(SystemExit, msg=k):
                validate(bad)


class Feed(LiveFeed):
    def __init__(self):
        super().__init__()
        self.src = 0

    def at(self, dt, bid, spread=0.2):
        self.src += 1
        self.ingest([(int(dt.timestamp() * 1000), bid, bid + spread, self.src)])


class ArenaDagTest(unittest.TestCase):
    def setUp(self):
        self.db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
        self.a = Arena(self.db, FakeTG(), {"spelers": 2}, seed=1, dag_cfg={"instap": "londen_azie"})

    def test_family_has_five_fixed_variants(self):
        ps = self.a._fam_players("DAG")
        self.assertEqual(sorted(p["regel"]["instap"] for p in ps), sorted(D.VARIANTEN))
        self.assertEqual([p["regel"]["instap"] for p in ps if p["basis"]], ["londen_azie"])
        b = Arena(self.db, FakeTG(), {"spelers": 2}, seed=2, dag_cfg={"instap": "newyork"})   # herstart, andere basis
        ps = b._fam_players("DAG")
        self.assertEqual(len(ps), 5)
        self.assertEqual([p["regel"]["instap"] for p in ps if p["basis"]], ["newyork"])
        self.assertIn("DAG", self.a.families())
        self.assertIn("meeloop", oa.describe(ps[0]["regel"]))
        self.a._last_evolve = None
        self.a._evolve_families(datetime(2026, 12, 16, tzinfo=UTC))   # geen evolutie binnen DAG
        self.assertEqual(len(self.a._fam_players("DAG")), 5)

    def test_paper_trade_trailing_and_exit_1650(self):
        rule = next(r for r in oa.dag_seeds() if r["instap"] == "newyork")
        self.a.players.clear()
        pid = self.a._born(rule, None, familie="DAG")
        day = date(2026, 12, 16)
        d1 = d1_series(day)
        ent = D.entry_utc(day, "newyork")
        f = Feed()
        f.at(ent - timedelta(minutes=2), 4000.0)
        self.a.step(ent - timedelta(minutes=2), f, 2.0, d1=d1)
        self.assertNotIn(pid, self.a.open)
        f.at(ent + timedelta(seconds=5), 4000.0)
        self.a.step(ent + timedelta(seconds=5), f, 2.0, d1=d1)
        o = self.a.open[pid]
        self.assertEqual(o["side"], "BUY")
        stop = round(4000.2 * 0.007, 2)
        self.assertAlmostEqual(o["stop"], stop)
        self.assertIsNone(o["tp"])
        self.assertEqual(o["tmax"], int(D.exit_utc(day).timestamp() * 1000))
        t = ent + timedelta(minutes=10)
        f.at(t, 4000.2 + stop - 1)                                     # < +1R: stop blijft
        self.a.step(t, f, 2.0, d1=d1)
        self.assertAlmostEqual(o["sl"], 4000.2 - stop)
        f.at(t + timedelta(minutes=1), 4000.2 + stop + 5)               # > +1R: stop = beste − 1R
        self.a.step(t + timedelta(minutes=1), f, 2.0, d1=d1)
        self.assertAlmostEqual(o["sl"], 4000.2 + 5)
        f.at(t + timedelta(minutes=2), 4000.2 + stop + 2)               # terug: stop blijft
        self.a.step(t + timedelta(minutes=2), f, 2.0, d1=d1)
        self.assertAlmostEqual(o["sl"], 4000.2 + 5)
        f.at(t + timedelta(minutes=3), 4000.2 + stop + 1)
        self.a.step(t + timedelta(minutes=3), f, 2.0, d1=d1)
        self.assertIn(pid, self.a.open)
        ex = D.exit_utc(day)
        f.at(ex + timedelta(seconds=1), 4000.2 + stop + 1)
        self.a.step(ex + timedelta(seconds=1), f, 2.0, d1=d1)
        self.assertNotIn(pid, self.a.open)
        why, = self.db.conn.execute("SELECT reden FROM arena_trades WHERE speler=?", (pid,)).fetchone()
        self.assertEqual(why, "tijd")
        f.at(ex + timedelta(minutes=5), 4000.0)                         # zelfde dag geen tweede instap
        self.a.step(ex + timedelta(minutes=5), f, 2.0, d1=d1)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM arena_trades WHERE speler=?", (pid,)).fetchone()[0], 1)

    def test_trailing_stop_hit_and_no_trend(self):
        rule = next(r for r in oa.dag_seeds() if r["instap"] == "londen")
        self.a.players.clear()
        pid = self.a._born(rule, None, familie="DAG")
        day = date(2026, 12, 16)
        ent = D.entry_utc(day, "londen")
        f = Feed()
        f.at(ent, 4000.0)
        self.a.step(ent, f, 2.0, d1=d1_series(day)[:10])               # geen trend → geen oefentrade
        self.assertNotIn(pid, self.a.open)
        self.a.fam_done.clear()
        f.at(ent + timedelta(seconds=30), 4000.0)
        self.a.step(ent + timedelta(seconds=30), f, 2.0, d1=d1_series(day, up=False))
        o = self.a.open[pid]
        self.assertEqual(o["side"], "SELL")
        st = o["stop"]
        f.at(ent + timedelta(minutes=5), 4000.0 - st - 3)               # winst > 1R
        self.a.step(ent + timedelta(minutes=5), f, 2.0)
        self.assertLess(o["sl"], 4000.0)
        f.at(ent + timedelta(minutes=6), o["sl"] + 0.5)                 # meeloopstop geraakt
        self.a.step(ent + timedelta(minutes=6), f, 2.0)
        r, why = self.db.conn.execute("SELECT r, reden FROM arena_trades WHERE speler=?", (pid,)).fetchone()
        self.assertEqual(why, "meeloopstop")
        self.assertGreater(r, 0)


if __name__ == "__main__":
    unittest.main()


class REnabledTest(unittest.TestCase):
    """Eigenaar 16-12-2026: R opent geen nieuwe posities meer, een open R-positie wordt nog beheerd."""

    def test_r_off_blocks_entries_but_manages_open(self):
        from types import SimpleNamespace
        from core.models import BUY, CLOSE, HOLD, Signal
        from strategy.multi_leg import MultiLegStrategy
        s = MultiLegStrategy({"r_enabled": False})
        s.g1w3 = SimpleNamespace(evaluate=lambda *a: Signal(HOLD, "x", None, meta={}))
        s.r = SimpleNamespace(evaluate=lambda m1, h1, pos: Signal(BUY, "omslag", None, meta={"leg": "R"}),
                              update=lambda h1: {})   # 18-12: regime wordt ook met R uit bijgewerkt
        out = s.evaluate_all([], [], [], [], {})
        self.assertFalse(any(x.meta.get("leg") == "R" and x.action == BUY for x in out))
        s.r = SimpleNamespace(evaluate=lambda m1, h1, pos: Signal(CLOSE, "omslag", None, meta={"leg": "R"}))
        out = s.evaluate_all([], [], [], [], {"R": SimpleNamespace(side="BUY")})
        self.assertTrue(any(x.meta.get("leg") == "R" and x.action == CLOSE for x in out))
        s.r = SimpleNamespace(evaluate=lambda m1, h1, pos: Signal(BUY, "omslag", None, meta={"leg": "R"}))
        out = s.evaluate_all([], [], [], [], {"R": SimpleNamespace(side="BUY")})
        self.assertTrue(all(not (x.meta.get("leg") == "R" and x.action == BUY) for x in out))
