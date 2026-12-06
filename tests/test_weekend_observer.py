import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.models import Candle
from data.db import Database
from mt5.sim_adapter import SimBroker
from strategy.weekend_observer import WeekendObserver
from tests.test_core import FakeTG

# vrijdag 04-12-2026 21:00 server (offset +2u) = 19:00 UTC; maandag 07-12 01:30 server = zondag 06-12 23:30 UTC
FRI = datetime(2026, 12, 4, 19, 0, tzinfo=timezone.utc)
MON = datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)


def setup():
    db, tg, b = Database(Path(tempfile.mkdtemp()) / "t.sqlite"), FakeTG(), SimBroker()
    b.server_offset = 7200
    return WeekendObserver(db, tg), b, db, tg


class WeekendObserverTests(unittest.TestCase):
    def test_full_weekend(self):
        obs, b, db, tg = setup()
        b.set_tick(3650.0, 3650.2)
        obs.step(FRI - timedelta(minutes=1), b, True)      # 20:59 server: nog niet
        self.assertEqual(tg.sent, [])
        obs.step(FRI, b, True)
        self.assertTrue(any("Zou nu KOPEN" in m for m in tg.sent))
        obs.step(FRI + timedelta(minutes=5), b, True)      # geen tweede instap
        self.assertEqual(sum("Zou nu KOPEN" in m for m in tg.sent), 1)
        obs.step(FRI + timedelta(days=1), b, False)        # zaterdag: niets
        self.assertEqual(obs.results(), [])
        b.set_tick(3660.0, 3660.2)
        obs.step(MON, b, True)
        r = obs.results()
        self.assertEqual(len(r), 1)
        self.assertAlmostEqual(r[0], (3660.0 / 3650.2 - 1) * 100 - 0.07 / 3650.2 * 100 - 0.766 / 3650 * 100, 6)
        self.assertEqual(b.sent_orders, [])
        self.assertIn("G1 totaal: 1 weekenden", obs.report())

    def test_not_on_other_days_or_closed_market(self):
        obs, b, db, tg = setup()
        b.set_tick(3650.0, 3650.2)
        obs.step(FRI - timedelta(days=1), b, True)         # donderdag 21:00 server
        obs.step(FRI, b, False)                            # markt dicht
        self.assertEqual(tg.sent, [])

    def test_missed_exit_reconstructed_or_incomplete(self):
        obs, b, db, tg = setup()
        b.set_tick(3650.0, 3650.2)
        obs.step(FRI, b, True)
        b.set_candles("M1", [Candle(MON + timedelta(minutes=k), 3655, 3656, 3654, 3655.5) for k in range(0, 20)])
        obs.step(MON + timedelta(hours=3), b, True)        # bot was maandag 01:30 uit
        self.assertEqual(len(obs.results()), 1)
        self.assertIn("achteraf", tg.sent[-1])
        obs2, b2, db2, tg2 = setup()
        b2.set_tick(3650.0, 3650.2)
        obs2.step(FRI, b2, True)
        obs2.step(MON + timedelta(hours=3), b2, True)      # geen M1-data
        self.assertEqual(obs2.results(), [])
        self.assertIn("ONVOLLEDIG", db2.conn.execute("SELECT reason FROM g1_obs").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
