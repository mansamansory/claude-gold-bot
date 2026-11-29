import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from crypto.btc_advisor import H4, Bar, BtcAdvisor, Snapshot, analyze, evaluate, result_r, trend_of
from data.db import Database

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def daily_up(n=260):
    return [Bar(T0 + timedelta(days=k), 50000 + 100 * k, 50100 + 100 * k, 49900 + 100 * k, 50050 + 100 * k) for k in range(n)]


def h4_pullback_then_bounce(start):
    bars, p = [], 80000.0
    for k in range(60):          # rustig stijgend
        bars.append(Bar(start + k * H4, p, p + 300, p - 300, p + 100)); p += 100
    for k in range(60, 75):      # terugval → RSI laag
        bars.append(Bar(start + k * H4, p, p + 200, p - 700, p - 500)); p -= 500
    bars.append(Bar(start + 75 * H4, p, p + 3200, p - 100, p + 3000))  # sterke opleving → RSI door 40
    return bars


class FakeTG:
    def __init__(self):
        self.sent = []

    def send(self, m):
        self.sent.append(m)
        return True


class FakeFeed:
    def __init__(self, snap):
        self.snap = snap

    def snapshot(self):
        return self.snap


class BtcTests(unittest.TestCase):
    def test_trend(self):
        self.assertEqual(trend_of(daily_up())[0], "STIJGEND")
        down = [Bar(b.t, 200000 - b.o, 200000 - b.l, 200000 - b.h, 200000 - b.c) for b in daily_up()]
        self.assertEqual(trend_of(down)[0], "DALEND")
        self.assertEqual(trend_of(daily_up(50))[0], "ONBEKEND")

    def test_buy_signal_levels(self):
        a = analyze(h4_pullback_then_bounce(T0 + timedelta(days=200)), daily_up())
        self.assertEqual(a.action, "BUY")
        risk = a.price - a.sl
        self.assertGreaterEqual(risk, a.atr - 1e-6)
        self.assertLessEqual(risk, 3 * a.atr + 1e-6)
        self.assertAlmostEqual(a.tp1 - a.price, 1.5 * risk)
        self.assertAlmostEqual(a.tp2 - a.price, 3 * risk)

    def test_no_buy_in_neutral_or_down_trend(self):
        h4 = h4_pullback_then_bounce(T0 + timedelta(days=200))
        down = [Bar(b.t, 200000 - b.o, 200000 - b.l, 200000 - b.h, 200000 - b.c) for b in daily_up()]
        self.assertEqual(analyze(h4, down).action, "HOLD")

    def test_evaluate_sl_first_and_tp2_and_time(self):
        t = T0
        same = [Bar(t, 100, 130, 80, 100)]  # SL 90 en TP2 130 in dezelfde candle → SL
        self.assertEqual(evaluate("BUY", 100, 90, 115, 130, same)[0], "STOP-LOSS")
        self.assertEqual(evaluate("BUY", 100, 90, 115, 130, [Bar(t, 100, 131, 95, 125)])[0], "TP2")
        self.assertEqual(evaluate("SELL", 100, 110, 85, 70, [Bar(t, 100, 105, 69, 75)])[0], "TP2")
        flat = [Bar(t + k * H4, 100, 101, 99, 100) for k in range(30)]
        self.assertEqual(evaluate("BUY", 100, 90, 115, 130, flat)[0], "TIJD (5 dagen)")
        self.assertIsNone(evaluate("BUY", 100, 90, 115, 130, flat[:5]))
        self.assertAlmostEqual(result_r("BUY", 100, 130, 10), (30 - 0.0025 * 230) / 10)

    def test_advisor_signal_once_tracking_and_report(self):
        db = Database(Path(tempfile.mkdtemp()) / "b.sqlite")
        tg = FakeTG()
        h4 = h4_pullback_then_bounce(T0 + timedelta(days=200))
        feed = FakeFeed(Snapshot(h4=h4, d1=daily_up(), updated_utc=h4[-1].t + H4))
        adv = BtcAdvisor(db, tg, feed, daily_nl="23:59")
        now = h4[-1].t + H4 + timedelta(minutes=5)
        adv.step(now)
        adv.step(now)
        self.assertEqual(sum("INFORMATIEF SIGNAAL" in m for m in tg.sent), 1)
        self.assertIn("KOPEN (BUY)", tg.sent[0])
        self.assertIn("ONBEWEZEN", tg.sent[0])
        # koers schiet door TP2 → signaal afgesloten met winst
        _, _, side, entry, sl, tp1, tp2, risk, _ = adv._open()
        nxt = Bar(h4[-1].t + H4, entry, tp2 + 10, entry - 1, tp2)
        feed.snap = Snapshot(h4=h4 + [nxt], d1=daily_up(), updated_utc=nxt.t + H4)
        adv.step(nxt.t + 2 * H4)
        self.assertEqual(len(adv.results()), 1)
        self.assertGreater(adv.results()[0], 2.5)
        self.assertIn("afgesloten", tg.sent[-1])
        rep = adv.report(nxt.t + 2 * H4)
        self.assertIn("Trackrecord model: 1 signalen", rep)

    def test_report_without_data_and_engine_command(self):
        from tests.test_core import make_engine
        db = Database(Path(tempfile.mkdtemp()) / "c.sqlite")
        adv = BtcAdvisor(db, FakeTG(), FakeFeed(Snapshot()))
        self.assertIn("Nog geen koersdata", adv.report(T0))
        e, _ = make_engine("SIGNAL_ONLY")
        self.assertIn("staan uit", e.handle_command("/btc"))
        e.btc = adv
        self.assertIn("BTC-EUR", e.handle_command("/btc"))

    def test_btc_error_does_not_stop_engine(self):
        from tests.test_core import make_engine
        e, _ = make_engine("SIGNAL_ONLY")

        class Boom:
            feed = None

            def step(self, now):
                raise RuntimeError("kapot")
        e.startup()
        e.btc = Boom()
        e.step()
        self.assertIn("BTC_ERROR", [r[0] for r in e.db.conn.execute("SELECT kind FROM events")])


if __name__ == "__main__":
    unittest.main()
