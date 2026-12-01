import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.models import Candle
from data.db import Database
from mt5.sim_adapter import SimBroker
from strategy.s1_observer import S1Observer, atr


class FakeTG:
    def __init__(self):
        self.sent = []

    def send(self, m):
        self.sent.append(m)
        return True


def setup(offset=7200):
    db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
    tg = FakeTG()
    b = SimBroker()
    b.server_offset = offset
    obs = S1Observer(db, tg)
    return obs, b, db, tg


def h1_candles(end_utc, rng=10.0):
    return [Candle(end_utc - timedelta(hours=k), 3600, 3600 + rng, 3600, 3600 + rng / 2) for k in range(20, 0, -1)]


# maandag 30-11-2026; offset +2u → 01:30 server = 23:30 UTC zondag
ENTRY = datetime(2026, 11, 29, 23, 30, tzinfo=timezone.utc)


class S1ObserverTests(unittest.TestCase):
    def test_atr(self):
        self.assertAlmostEqual(atr(h1_candles(ENTRY, 10.0)), 10.0)

    def test_entry_once_then_time_exit_with_costs(self):
        obs, b, db, tg = setup()
        b.set_candles("H1", h1_candles(ENTRY))
        b.set_tick(3650.0, 3650.2)
        obs.step(ENTRY, b, True)
        obs.step(ENTRY + timedelta(minutes=1), b, True)  # geen tweede instap
        self.assertEqual(sum("Zou nu KOPEN" in m for m in tg.sent), 1)
        self.assertEqual(b.sent_orders, [])              # NOOIT orders
        b.set_tick(3660.0, 3660.2)
        obs.step(ENTRY + timedelta(minutes=149), b, True)  # 03:59 server
        r = obs.results()
        self.assertEqual(len(r), 1)
        self.assertAlmostEqual(r[0], (3660.0 - 3650.2 - 0.07) / 15.0, places=6)

    def test_regime_logged(self):
        from strategy.s1_observer import regime
        obs, b, db, tg = setup()
        b.set_candles("H1", h1_candles(ENTRY))
        # 300 dalende dagen, laatste dagen extra beweeglijk → trend neer, vol hoog
        d1 = [Candle(ENTRY - timedelta(days=301 - i), 4000 - i, 4000 - i + (40 if i > 290 else 5),
                     4000 - i - (40 if i > 290 else 5), 4000 - i) for i in range(1, 301)]
        b.set_candles("D1", d1)
        self.assertEqual(regime(d1), "trend_neer_vol_hoog")
        b.set_tick(3650.0, 3650.2)
        obs.step(ENTRY, b, True)
        self.assertEqual(db.conn.execute("SELECT regime FROM s1_obs").fetchone()[0], "trend_neer_vol_hoog")
        self.assertIn("Marktregime: trend neer vol hoog", tg.sent[0])
        self.assertEqual(regime(d1[:100]), "onbekend")

    def test_stop_on_bid(self):
        obs, b, db, tg = setup()
        b.set_candles("H1", h1_candles(ENTRY))
        b.set_tick(3650.0, 3650.2)
        obs.step(ENTRY, b, True)
        b.set_tick(3635.1, 3635.3)  # bid onder stop 3635.2
        obs.step(ENTRY + timedelta(minutes=20), b, True)
        self.assertAlmostEqual(obs.results()[0], (3635.2 - 3650.2 - 0.07) / 15.0, places=3)
        self.assertTrue(any("STOP" in m for m in tg.sent))

    def test_no_entry_outside_window_weekend_closed_or_unverified(self):
        obs, b, db, tg = setup()
        b.set_candles("H1", h1_candles(ENTRY))
        b.set_tick(3650.0, 3650.2)
        obs.step(ENTRY - timedelta(minutes=5), b, True)       # 01:25 server
        obs.step(ENTRY, b, False)                             # markt niet OPEN
        sat = ENTRY - timedelta(days=2)                       # zaterdag
        obs.step(sat, b, True)
        b.clock_verified = False
        obs.step(ENTRY, b, True)
        self.assertEqual(tg.sent, [])

    def test_missed_exit_reconstructed_from_m1(self):
        obs, b, db, tg = setup()
        b.set_candles("H1", h1_candles(ENTRY))
        b.set_tick(3650.0, 3650.2)
        obs.step(ENTRY, b, True)
        # bot was uit; M1-historie: geen stop, laatste candle vóór 03:59 server sluit op 3655
        m1 = [Candle(ENTRY + timedelta(minutes=k), 3652, 3653, 3651, 3655 if k == 149 else 3652)
              for k in range(0, 150)]
        b.set_candles("M1", m1)
        obs.step(ENTRY + timedelta(hours=6), b, True)
        self.assertAlmostEqual(obs.results()[0], (3655 - 3650.2 - 0.07) / 15.0, places=6)
        self.assertTrue(any("achteraf" in m for m in tg.sent))

    def test_missing_data_not_counted(self):
        obs, b, db, tg = setup()
        b.set_candles("H1", h1_candles(ENTRY))
        b.set_tick(3650.0, 3650.2)
        obs.step(ENTRY, b, True)
        obs.step(ENTRY + timedelta(hours=6), b, True)  # geen M1-data
        self.assertEqual(obs.results(), [])
        self.assertTrue(any("telt niet mee" in m for m in tg.sent))

    def test_engine_command_and_error_isolation(self):
        from tests.test_core import make_engine
        e, br = make_engine("SIGNAL_ONLY")
        self.assertIsNotNone(e.s1)
        self.assertIn("S1-OBSERVATIE", e.handle_command("/s1"))
        e.s1.step = lambda *a: (_ for _ in ()).throw(RuntimeError("kapot"))
        e.startup()
        e.step()  # fout in observatie stopt de engine niet
        kinds = [r[0] for r in e.db.conn.execute("SELECT kind FROM events")]
        self.assertIn("S1_OBS_ERROR", kinds)
        self.assertFalse(e.safety_stop)


if __name__ == "__main__":
    unittest.main()
