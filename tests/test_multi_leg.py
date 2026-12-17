import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from core.config import ROOT, validate
from core.engine import Engine
from core.models import BUY, HOLD, SELL, Candle, Position, Signal
from data.db import Database
from mt5.sim_adapter import DEFAULT_SPEC, SimBroker
from risk.risk_manager import RiskContext, RiskManager
from strategy.multi_leg import MultiLegStrategy
from strategy.regime_learning import RegimeLearner
from strategy.regime_r import BEAR, BULL, RegimeR, regimes
from tests.test_core import FakeTG, market

CFG = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
# Deze tests toetsen de MECHANIEK met de plafondwaarden van 14-12 (2% per trade, R aan). De actuele instellingen op de pc
# (16-12: 0,5% en R uit, besluit eigenaar) staan los daarvan.
CFG["risk"]["risk_per_trade_pct"] = 2.0
CFG["strategy"]["r_enabled"] = True
UTC = timezone.utc


def flip_series(end: datetime, up=True):
    """H1-candles: lange daling, dan stijging; afgekapt precies op de eerste omslag naar BULL (of BEAR)."""
    px, closes = 2000.0, []
    for i in range(400):
        px += -1.0 if i < 300 else 4.0
        closes.append(px if up else 4000 - px)
    cs = [Candle(end - timedelta(hours=len(closes) - k), c, c + 1, c - 1, c) for k, c in enumerate(closes)]
    rg = regimes(cs)
    want = BULL if up else BEAR
    i = next(k for k in range(250, len(cs)) if rg[k] == want and rg[k - 1] != want)
    cs = cs[: i + 1]
    shift = end - (cs[-1].open_utc + timedelta(hours=1))
    return [Candle(c.open_utc + shift, c.open, c.high, c.low, c.close) for c in cs]


class CapsTest(unittest.TestCase):
    def test_owner_caps(self):
        validate(json.loads(json.dumps(CFG)))
        for k, v in (("risk_per_trade_pct", 2.5), ("max_open_positions", 4), ("max_volume_lots", 0.13),
                     ("max_daily_loss_pct", 7), ("max_total_drawdown_pct", 16)):
            bad = json.loads(json.dumps(CFG))
            bad["risk"][k] = v
            with self.assertRaises(SystemExit, msg=k):
                validate(bad)

    def test_volume_bounds(self):
        r = RiskManager(CFG["risk"])
        vol, _, _ = r.position_size(10_000, 2000.0, 1999.0, DEFAULT_SPEC)       # 2% bij 1 USD stop → 2 lot → max 0,12
        self.assertAlmostEqual(vol, 0.12)
        vol, _, _ = r.position_size(10_000, 2000.0, 1975.0, DEFAULT_SPEC)       # 200 / 2500 = 0,08 lot
        self.assertAlmostEqual(vol, 0.08)

    def test_open_risk_blocks(self):
        r = RiskManager(CFG["risk"])
        base = RiskContext(10_000, 10_000, 10_000, 1, 0, 20, "OPEN", 9_000)
        self.assertTrue(r.check_new_trade(RiskContext(**{**base.__dict__, "open_risk_pct": 3.9})).allowed)
        self.assertFalse(r.check_new_trade(RiskContext(**{**base.__dict__, "open_risk_pct": 4.5})).allowed)
        self.assertFalse(r.check_new_trade(RiskContext(**{**base.__dict__, "open_bot_positions": 3})).allowed)
        p = Position(1, BUY, 0.08, 2000.0, 1975.0, 2050.0, 1, "CGB-R-x", 0.0)
        self.assertAlmostEqual(RiskManager.open_risk_pct([p], 10_000, DEFAULT_SPEC), 2.0)


class RegimeTest(unittest.TestCase):
    def test_switch_buy_and_filters(self):
        end = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)                     # dinsdag 10:00 NY
        h1 = flip_series(end)
        m1 = [Candle(end, h1[-1].close, h1[-1].close, h1[-1].close, h1[-1].close)]
        s = RegimeR({}).evaluate(m1, h1)
        self.assertEqual(s.action, BUY)
        self.assertLessEqual(s.entry_ref - s.sl, 0.006 * s.entry_ref + 1e-6)
        self.assertAlmostEqual(s.tp - s.entry_ref, 2 * (s.entry_ref - s.sl), places=1)
        self.assertEqual(RegimeR({}).evaluate(m1, h1, None).meta["leg"], "R")
        self.assertFalse(RegimeR.entry_allowed(datetime(2026, 12, 18, 18, 0, tzinfo=UTC))[0])   # vr 13:00 NY
        self.assertFalse(RegimeR.entry_allowed(datetime(2026, 12, 15, 21, 0, tzinfo=UTC))[0])   # 16:00 NY
        late = [Candle(end + timedelta(minutes=9), 1, 1, 1, 1)]
        self.assertEqual(RegimeR({}).evaluate(late, h1).action, HOLD)        # > 5 min na het slot

    def test_bear_switch_sell_and_close_on_opposite(self):
        end = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)
        h1 = flip_series(end, up=False)
        m1 = [Candle(end, h1[-1].close, h1[-1].close, h1[-1].close, h1[-1].close)]
        self.assertEqual(RegimeR({}).evaluate(m1, h1).action, SELL)
        long_pos = Position(1, BUY, 0.05, 2000, 1990, 2020, 1, "CGB-R-x", 0, end - timedelta(hours=3))
        self.assertEqual(RegimeR({}).evaluate(m1, h1, long_pos).action, "CLOSE")

    def test_watch_messages(self):
        with tempfile.TemporaryDirectory() as t:
            db, tg = Database(Path(t) / "x.db"), FakeTG()
            lr = RegimeLearner(db, tg)
            now = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)
            lr._watch("D1", BEAR, now)
            self.assertEqual(tg.sent, [])                                   # eerste stand: geen melding
            lr._watch("D1", BULL, now + timedelta(days=1))
            self.assertIn("DAG (D1)", tg.sent[-1])
            self.assertIn("BEARISH → 🟢 BULLISH", tg.sent[-1])
            self.assertIn("BULLISH", lr.status_text())
            db.conn.close()


class EngineMultiLegTest(unittest.TestCase):
    @staticmethod
    def make(_self=None):
        cfg = json.loads(json.dumps(CFG))
        cfg["data"]["sessions_server_time"] = {d: [["00:00", "24:00"]] for d in market.DAYS}
        cfg["alerts"] = {"short_glitch_seconds": 0}
        b = SimBroker()
        now = datetime.now(UTC).replace(second=0, microsecond=0)
        for tf, sec in (("M1", 60), ("M5", 300), ("M15", 900)):
            b.set_candles(tf, [Candle(now - timedelta(seconds=sec * k), 2000, 2001, 1999, 2000) for k in range(200, 0, -1)])
        b.set_candles("H1", flip_series(now))
        b.set_tick(2000.0, 2000.2)
        tmp = Path(tempfile.mkdtemp())
        e = Engine(cfg, b, Database(tmp / "t.sqlite"), FakeTG(), MultiLegStrategy(cfg["strategy"]), RiskManager(cfg["risk"]))
        e.strategy.g1w3.evaluate = lambda *a, **k: Signal(HOLD, "test")
        return e, b

    def test_r_opens_beside_g1_and_closes_only_itself(self):
        e, b = self.make()
        with mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (True, ""))):
            self.assertTrue(e.startup())
            b._pos[1] = Position(1, BUY, 0.01, 1990.0, 1980.0, 2010.0, e.magic, "CGB-G1-abc", 0.0)
            e.known_tickets.add(1)
            e.step()
        legs = e._legs(b.positions(e.magic))
        self.assertEqual(set(legs), {"G1", "R"})
        self.assertTrue(legs["R"].comment.startswith("CGB-R-"))
        self.assertIsNotNone(e.rlearner)
        self.assertTrue(e.db.conn.execute("SELECT COUNT(*) FROM r_shadow").fetchone()[0] >= 2)
        e._handle_signal(Signal("CLOSE", "test", meta={"leg": "R"}), b.tick(), b.account(),
                         b.positions(e.magic), None)
        self.assertEqual(set(e._legs(b.positions(e.magic))), {"G1"})


if __name__ == "__main__":
    unittest.main()


class EngineEfficiencyTest(unittest.TestCase):
    def test_retry_after_spread_block_and_cache(self):
        e, b = EngineMultiLegTest.make(None)
        calls = []
        orig = b.candles
        b.candles = lambda tf, n: (calls.append(tf), orig(tf, n))[1]
        with mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (True, ""))):
            self.assertTrue(e.startup())
            b.set_tick(2000.0, 2001.0)                       # spread 100 punten > limiet 40 → geblokkeerd
            e.step()
            self.assertEqual(b.sent_orders, [])
            self.assertTrue(e.db.conn.execute("SELECT COUNT(*) FROM signals WHERE outcome LIKE 'GEBLOKKEERD%Spread%'")
                            .fetchone()[0] >= 1)
            b.set_tick(2000.0, 2000.2)                       # spread weer normaal → volgende minuut opnieuw
            e.last_eval_candle = None
            e.step()
        self.assertEqual(len(b.sent_orders), 1)
        self.assertTrue(b.sent_orders[0]["comment"].startswith("CGB-R-"))
        e.last_eval_candle = None
        e.step()
        self.assertEqual(len(b.sent_orders), 1)              # geen tweede R-positie
        self.assertIn("Hoofdlus", e.perf_line())

    def test_g1w3_release(self):
        from strategy.weekend_g1_w3 import WeekendG1W3Strategy
        s = WeekendG1W3Strategy({})
        fri = datetime(2026, 12, 18, 19, 1, tzinfo=UTC)      # vrijdag 14:01 NY
        m1 = [Candle(fri, 4000, 4000, 4000, 4000)]
        sig = s.evaluate(m1, [], [])
        self.assertEqual(sig.action, BUY)
        self.assertEqual(s.evaluate(m1, [], []).action, HOLD)   # zonder release: niet opnieuw
        s.release(sig)
        self.assertEqual(s.evaluate(m1, [], []).action, BUY)    # na release: opnieuw binnen het venster

    def test_h1_cache(self):
        e, b = EngineMultiLegTest.make(None)
        calls = []
        orig = b.candles
        b.candles = lambda tf, n: (calls.append(tf), orig(tf, n))[1]
        t = datetime(2026, 12, 15, 10, 20, tzinfo=UTC)
        e._candles_cached("H1", 1000, t)
        e._candles_cached("H1", 1000, t + timedelta(minutes=5))
        self.assertEqual(calls.count("H1"), 1)
        e._candles_cached("H1", 1000, t + timedelta(minutes=41))  # nieuw uur
        self.assertEqual(calls.count("H1"), 2)


class CloseSignalRegressionTest(unittest.TestCase):
    def test_overview_and_chart_after_close_signal(self):
        e, b = EngineMultiLegTest.make(None)
        e.startup()
        e.db.signal(Signal("CLOSE", "W3: maandag voorbij", datetime.now(UTC), meta={"leg": "W3"}), "AUTO_DEMO", "CLOSE FILLED")
        self.assertIn("OVERZICHT", e.overview())
        png, cap = e.chart("/grafiek M15")
        self.assertIsNotNone(png)


class InfraTest(unittest.TestCase):
    def test_hold_dedupe_and_alive(self):
        e, b = EngineMultiLegTest.make(None)
        e.startup()
        e.stop_file = Path(tempfile.mkdtemp()) / "STOP"
        before = e.db.conn.execute("SELECT COUNT(*) FROM signals WHERE action='HOLD'").fetchone()[0]
        for _ in range(5):
            e._handle_signal(Signal(HOLD, "R: regime BEARISH, geen omslag", meta={"leg": "R"}), None, None, [], None)
        e._handle_signal(Signal(HOLD, "R: andere reden", meta={"leg": "R"}), None, None, [], None)
        after = e.db.conn.execute("SELECT COUNT(*) FROM signals WHERE action='HOLD'").fetchone()[0]
        self.assertEqual(after - before, 2)                          # 6 aanroepen → 2 regels
        e._touch_alive()
        self.assertTrue((e.stop_file.parent / "alive").exists())
        self.assertEqual(e.db.conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")

    def test_watchdog_alive_hang(self):
        from tools.watchdog import decide
        self.assertEqual(decide(True, "START", 5, {}, 1e9, alive_age_min=1)[0], "ok")
        self.assertEqual(decide(True, "START", 5, {}, 1e9, alive_age_min=15)[0], "hang_alert")
        self.assertEqual(decide(True, "START", 80, {}, 1e9)[0], "ok")      # zonder alive: oude regel (90 min)

    def test_news_min_minutes(self):
        from news.feed import NewsService
        calls = []
        svc = NewsService({"calendar_url": "x", "rss_feeds": [{"name": "G", "url": "u", "min_minutes": 30}],
                           "currencies": ["USD"], "blackout_impacts": ["High"]})
        svc._get = lambda key, url: (calls.append(key), b"<rss><channel></channel></rss>")[1]
        svc.refresh()
        svc.refresh()
        self.assertEqual(calls.count("G"), 1)                          # tweede keer uit de cache


class G1W3MetenTest(unittest.TestCase):
    """Eigenaar 17-12-2026: G1/W3 alleen meten (PF < 1,30); open posities wel beheren."""

    def test_entry_becomes_hold_close_stays(self):
        from datetime import datetime, timezone
        from core.models import Signal
        from strategy.multi_leg import MultiLegStrategy
        t = datetime(2026, 12, 18, 21, 0, tzinfo=timezone.utc)
        for g1w3_on, act, want in ((False, "BUY", "HOLD"), (True, "BUY", "BUY"), (False, "CLOSE", "CLOSE")):
            st = MultiLegStrategy({"g1w3_enabled": g1w3_on, "r_enabled": False})
            st.g1w3.evaluate = lambda *a, act=act: Signal(act, "test", t, meta={"leg": "G1"})
            st.r.evaluate = lambda *a: Signal("HOLD", "", t, meta={"leg": "R"})
            out = st.evaluate_all([], [], [], [], {"G1": None})
            self.assertEqual(out[0].action, want, (g1w3_on, act))
