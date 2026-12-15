import json
import random
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import market
from core.config import ROOT, validate
from core.engine import Engine, closed_only
from core.metrics import summarize
from core.models import BUY, SELL, Candle, Signal
from core.timeutil import (UTC, ClockNotVerified, ServerClock, ensure_utc, fmt_nl,
                           to_nl)
from data.db import Database
from mt5.sim_adapter import DEFAULT_SPEC, SimBroker
from risk.risk_manager import RiskContext, RiskManager
from strategy.indicators import atr, ema, rsi

CFG = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))


class TimeTests(unittest.TestCase):
    def test_naive_rejected(self):
        with self.assertRaises(ValueError):
            ensure_utc(datetime(2026, 1, 1))

    def test_dst_presentation(self):
        winter = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
        summer = datetime(2026, 7, 15, 12, 0, tzinfo=UTC)
        self.assertEqual(to_nl(winter).hour, 13)
        self.assertEqual(to_nl(summer).hour, 14)
        # DST-overgang 29-03-2026 01:00 UTC
        before = datetime(2026, 3, 29, 0, 59, tzinfo=UTC)
        after = datetime(2026, 3, 29, 1, 0, tzinfo=UTC)
        self.assertEqual(to_nl(before).strftime("%H:%M"), "01:59")
        self.assertEqual(to_nl(after).strftime("%H:%M"), "03:00")
        self.assertIn("CEST", fmt_nl(summer))

    def test_server_clock_measures_offset(self):
        c = ServerClock(required_samples=3)
        real = 1_780_000_000.0
        offset = 3 * 3600  # broker op UTC+3 — niet hardcoded, gemeten
        with self.assertRaises(ClockNotVerified):
            c.server_to_utc(real)
        c.observe(real + offset - 2, real)  # eerste observatie telt niet (geen vers bewijs)
        for k in range(1, 4):
            c.observe(real + offset + k - 0.3, real + k)
        self.assertTrue(c.verified)
        self.assertEqual(c.offset_seconds, offset)
        self.assertEqual(c.server_to_utc(real + offset).timestamp(), real)

    def test_server_clock_ignores_repeated_tick(self):
        c = ServerClock(required_samples=2)
        for k in range(5):
            c.observe(1000.0, 1000.0 + k)  # tick schuift niet op -> geen meting
        self.assertFalse(c.verified)

    def test_server_clock_dst_change_requires_reverification(self):
        c = ServerClock(required_samples=2)
        t = 1_780_000_000.0
        for k in range(3):
            c.observe(t + 7200 + k, t + k)
        self.assertEqual(c.offset_seconds, 7200)
        c.observe(t + 3600 * 3 + 10, t + 10)
        self.assertFalse(c.verified)  # geen trading tijdens onzekerheid
        c.observe(t + 3600 * 3 + 11, t + 11)
        self.assertEqual(c.offset_seconds, 10800)

    def test_broker_rule_ny_close(self):
        from core.timeutil import ny_close_offset, server_epoch_to_utc_ny_close
        self.assertEqual(ny_close_offset(datetime(2026, 8, 20, 12, tzinfo=UTC)), 10800)   # US-zomertijd
        self.assertEqual(ny_close_offset(datetime(2026, 11, 27, 2, tzinfo=UTC)), 7200)   # gemeten 27-11: +7200
        # Zondagopening goud = 18:00 New York: in zomer 22:00 UTC, in winter 23:00 UTC
        summer_open_server = datetime(2026, 8, 24, 1, 1, tzinfo=UTC).timestamp()  # 01:01 servertijd
        self.assertEqual(server_epoch_to_utc_ny_close(summer_open_server),
                         datetime(2026, 8, 23, 22, 1, tzinfo=UTC))
        winter_open_server = datetime(2026, 11, 23, 1, 1, tzinfo=UTC).timestamp()
        self.assertEqual(server_epoch_to_utc_ny_close(winter_open_server),
                         datetime(2026, 11, 22, 23, 1, tzinfo=UTC))

    def test_market_classification(self):
        ses = CFG["data"]["sessions_server_time"]
        off = 2 * 3600  # voorbeeld: server op UTC+2 (in productie gemeten)
        sat = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
        tue = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
        self.assertEqual(market.classify(True, True, 400, 30, sat, ses, off), market.CLOSED)
        self.assertEqual(market.classify(True, True, 400, 30, tue, ses, off), market.STALE)
        self.assertEqual(market.classify(True, True, 2, 30, tue, ses, off), market.OPEN)
        self.assertEqual(market.classify(False, True, 2, 30, tue, ses, off), market.DISCONNECTED)
        self.assertEqual(market.classify(True, False, None, 30, tue, ses, None), market.CLOCK_UNVERIFIED)

    def test_daily_break_is_closed_not_stale(self):
        ses = CFG["data"]["sessions_server_time"]
        # dinsdag 22:30 UTC = woensdag 00:30 servertijd (UTC+2) -> dagelijkse pauze
        brk = datetime(2026, 11, 24, 22, 30, tzinfo=UTC)
        self.assertEqual(market.classify(True, True, 1800, 30, brk, ses, 7200), market.CLOSED)
        # met server op UTC+3 valt dezelfde UTC-tijd (01:30 server) WEL in de sessie
        self.assertEqual(market.classify(True, True, 2, 30, brk, ses, 10800), market.OPEN)
        # vrijdag 23:56 servertijd -> gesloten
        fri = datetime(2026, 11, 27, 21, 56, tzinfo=UTC)
        self.assertEqual(market.classify(True, True, 2, 30, fri, ses, 7200), market.CLOSED)

    def test_closed_candles_only(self):
        now = datetime(2026, 11, 24, 12, 0, 30, tzinfo=UTC)
        cs = [Candle(now.replace(second=0) - timedelta(minutes=k), 1, 1, 1, 1) for k in (2, 1, 0)]
        self.assertEqual(len(closed_only(cs, "M1", now)), 2)


class IndicatorTests(unittest.TestCase):
    def test_ema_constant(self):
        self.assertAlmostEqual(ema([5.0] * 30, 10)[-1], 5.0)

    def test_rsi_extremes(self):
        self.assertEqual(rsi([float(i) for i in range(40)], 14)[-1], 100.0)
        self.assertLess(rsi([float(40 - i) for i in range(40)], 14)[-1], 1)

    def test_atr_constant_range(self):
        n = 40
        self.assertAlmostEqual(atr([2.0] * n, [1.0] * n, [1.5] * n, 14)[-1], 1.0)


LEGACY_RISK = {**CFG["risk"], "risk_per_trade_pct": 0.25, "max_open_positions": 1, "max_daily_loss_pct": 1.0,
               "max_total_drawdown_pct": 3.0}


class RiskTests(unittest.TestCase):
    """Rekenmechaniek met de oude (strenge) waarden; de nieuwe plafonds staan in test_multi_leg."""
    def setUp(self):
        self.r = RiskManager(LEGACY_RISK)

    def test_position_size(self):
        # 10.000 equity, 0,25% = 25 USD; SL 5,00 USD -> 500 ticks x 1 USD = 500/lot -> 0,05 lot
        vol, risk_money, _ = self.r.position_size(10_000, 2000.0, 1995.0, DEFAULT_SPEC)
        self.assertAlmostEqual(vol, 0.05)
        self.assertLessEqual(risk_money, 25.0 + 1e-9)

    def test_min_lot_exceeds_risk(self):
        vol, _, why = self.r.position_size(1_000, 2000.0, 1950.0, DEFAULT_SPEC)
        self.assertIsNone(vol)
        self.assertIn("Minimale lotgrootte", why)

    def test_limits_block(self):
        ok = RiskContext(10_000, 10_000, 10_000, 0, 0, 20, "OPEN", 9_000)
        self.assertTrue(self.r.check_new_trade(ok).allowed)
        cases = [dict(equity=9_890), dict(open_bot_positions=1), dict(spread_points=99),
                 dict(market_status="VEROUDERD"), dict(paused=True), dict(safety_stop=True)]
        for c in cases:
            ctx = RiskContext(**{**ok.__dict__, **c})
            self.assertFalse(self.r.check_new_trade(ctx).allowed, c)

    def test_config_caps(self):
        bad = json.loads(json.dumps(CFG))
        bad["risk"]["risk_per_trade_pct"] = 2.5
        with self.assertRaises(SystemExit):
            validate(bad)
        live = json.loads(json.dumps(CFG))
        live["mode"] = "AUTO_LIVE"
        with self.assertRaises(SystemExit):
            validate(live)


class FakeTG:
    def __init__(self):
        import queue
        self.sent, self.commands = [], queue.Queue()

    def send(self, t, retries=0):
        self.sent.append(t)
        return True

    def send_buttons(self, t, buttons):
        self.sent.append(t)
        self.buttons = buttons
        return 4242

    def answer_callback(self, cb_id, text):
        self.answers = getattr(self, "answers", []) + [text]

    def remove_buttons(self, mid):
        self.removed = getattr(self, "removed", []) + [mid]

    def start_polling(self): pass
    def stop(self): pass


class FixedStrategy:
    name = "TEST"

    def __init__(self, action):
        self.action = action

    def evaluate(self, m1, m5, m15, side=None):
        e = 2000.0
        if self.action == BUY:
            return Signal(BUY, "test", m1[-1].open_utc, e, e - 5, e + 7.5)
        return Signal(self.action, "test", m1[-1].open_utc)


def make_engine(mode="AUTO_DEMO", action=BUY, demo=True):
    cfg = json.loads(json.dumps(CFG))
    cfg["mode"] = mode
    # tests moeten op elk moment slagen: in de simulator is de markt altijd open
    cfg["data"]["sessions_server_time"] = {d: [["00:00", "24:00"]] for d in market.DAYS}
    cfg["alerts"] = {"short_glitch_seconds": 0}   # bestaande tests: melding direct (vertraging apart getest)
    tmp = Path(tempfile.mkdtemp())
    b = SimBroker(demo=demo)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    for tf, sec in (("M1", 60), ("M5", 300), ("M15", 900)):
        b.set_candles(tf, [Candle(now - timedelta(seconds=sec * k), 2000, 2001, 1999, 2000)
                           for k in range(200, 0, -1)])
    b.set_tick(2000.0, 2000.2)
    e = Engine(cfg, b, Database(tmp / "t.sqlite"), FakeTG(), FixedStrategy(action), RiskManager(cfg["risk"]))
    if getattr(e, "macro", None) is not None:
        e.macro.fetch = lambda url: {}          # tests nooit het internet op (BLS)
    if getattr(e, "kanalen", None) is not None:
        e.kanalen.fetch = lambda url: ""         # tests nooit het internet op (Telegram)
    return e, b


class EngineTests(unittest.TestCase):
    def test_auto_demo_opens_one_protected_position(self):
        e, b = make_engine()
        self.assertTrue(e.startup())
        e.step()
        ps = b.positions(e.magic)
        self.assertEqual(len(ps), 1)
        self.assertGreater(ps[0].sl, 0)  # broker-side stop-loss verplicht
        self.assertTrue(any("UITGEVOERD" in m for m in e.tg.sent))
        e.last_eval_candle = None
        e.step()  # nieuwe evaluatie: geen tweede positie
        self.assertEqual(len(b.positions(e.magic)), 1)
        self.assertEqual(len(b.sent_orders), 1)

    def test_unknown_order_blocks_duplicates(self):
        e, b = make_engine()
        e.startup()
        b.fail_next_order = "UNKNOWN"
        e.step()
        e.last_eval_candle = None
        e.step()
        self.assertEqual(len(b.sent_orders), 1)  # geen herhaalde order bij onbekende status

    def test_signal_only_never_orders(self):
        e, b = make_engine("SIGNAL_ONLY")
        e.startup()
        e.step()
        self.assertEqual(b.sent_orders, [])
        self.assertTrue(any("VOORGESTELD" in m for m in e.tg.sent))

    def test_live_account_never_auto_trades(self):
        e, b = make_engine("AUTO_DEMO", demo=False)
        e.startup()
        self.assertEqual(e.mode, "SIGNAL_ONLY")
        e.step()
        self.assertEqual(b.sent_orders, [])

    def test_stale_data_blocks(self):
        e, b = make_engine()
        e.startup()
        b.set_tick(2000.0, 2000.2, datetime(2026, 11, 24, 12, 0, tzinfo=UTC))  # dinsdag, oud
        e.step()
        self.assertEqual(b.sent_orders, [])

    def test_close_detected_and_reported(self):
        e, b = make_engine()
        e.startup()
        e.step()
        t = b.positions(e.magic)[0].ticket
        b.sim_close(t, 1995.0, "SL")
        e.step()
        self.assertEqual(len(e.db.trades()), 1)
        msg = next(m for m in e.tg.sent if "GESLOTEN" in m)
        self.assertIn("stop-loss geraakt", msg)
        self.assertIn("Strategie:", msg)          # welke poot
        self.assertRegex(msg, r"\(-\d+\.\d\dR\)")  # resultaat in R

    def test_pause_and_stop_commands(self):
        e, b = make_engine()
        e.startup()
        e.handle_command("/pause")
        e.step()
        self.assertEqual(b.sent_orders, [])
        e.handle_command("/stop")
        e.handle_command("/confirm")
        self.assertEqual(e.mode, "SIGNAL_ONLY")

    def test_manual_trades_ignored(self):
        e, b = make_engine()
        e.startup()
        b.market_order(SELL, 1.0, 2010, 1990, magic=999, comment="manual")
        self.assertEqual(e.broker.positions(e.magic), [])


class ExportTests(unittest.TestCase):
    def test_collect_history_terminates_and_moves_back(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        from export_history import collect_history
        calls = []
        end = datetime(2026, 11, 27, tzinfo=UTC)

        def fetch(a, z):
            calls.append((a, z))
            if a < datetime(2026, 8, 1, tzinfo=UTC):
                return [Candle(a, 1, 1, 1, 1)]  # broker geeft 1 candle: einde historie
            return [Candle(a + timedelta(minutes=i), 1, 1, 1, 1) for i in range(200)]
        found = collect_history(fetch, end, 24, verbose=False)
        self.assertLess(len(calls), 30)                       # eindigt na 3 lege weken
        self.assertEqual(len({c[0] for c in calls}), len(calls))  # nooit hetzelfde blok
        self.assertTrue(all(z <= prev for (_, z), (prev, _) in zip(calls[1:], calls)))
        self.assertGreater(len(found), 0)


class BacktestTests(unittest.TestCase):
    def test_runs_on_synthetic_walk(self):
        from backtest.engine import run
        rnd = random.Random(7)
        t0 = datetime(2026, 1, 5, 0, 0, tzinfo=UTC)
        price, cs = 2000.0, []
        for k in range(3000):
            o = price
            price += rnd.gauss(0, 0.6)
            cs.append(Candle(t0 + timedelta(minutes=k), o, max(o, price) + 0.2, min(o, price) - 0.2, price))
        res = run(cs, CFG)
        s = res["summary"]
        self.assertEqual(s["trades"], len(res["trades"]))
        for t in res["trades"]:
            self.assertGreater(t["volume"], 0)

    def test_metrics(self):
        s = summarize([10, -5, 20, -5], 1000)
        self.assertEqual(s["trades"], 4)
        self.assertEqual(s["profit_factor"], 3.0)
        self.assertEqual(s["max_drawdown"], 5)


if __name__ == "__main__":
    unittest.main()
