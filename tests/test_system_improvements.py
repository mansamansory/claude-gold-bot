import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from core import market
from core.holidays import easter, special_day
from core.timeutil import iso
from tests.test_core import make_engine


class HolidayTests(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(easter(2027), date(2027, 3, 28))
        self.assertEqual(special_day(date(2027, 3, 26)), "Goede Vrijdag")
        self.assertEqual(special_day(date(2026, 11, 26)), "Thanksgiving")
        self.assertEqual(special_day(date(2026, 11, 27)), "Black Friday (halve dag)")
        self.assertEqual(special_day(date(2026, 6, 19)), "Juneteenth")
        self.assertIsNone(special_day(date(2021, 6, 18)))          # vóór 2022 geen Juneteenth
        self.assertEqual(special_day(date(2027, 7, 5)), "Independence Day")   # 4 juli = zondag → maandag
        self.assertIsNone(special_day(date(2026, 12, 7)))

    def test_black_friday_afternoon_is_closed_not_stale(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        e.step()
        e.tg.sent.clear()
        bf = datetime(2026, 11, 27, 19, 50, tzinfo=timezone.utc)   # 14:50 NY
        # STALE-classificatie op Black Friday na 12:00 NY wordt GESLOTEN
        with mock.patch("core.engine.utc_now", return_value=bf), \
             mock.patch("core.engine.market.classify", return_value=market.STALE):
            e.step()
        self.assertEqual(e.status, market.CLOSED)
        self.assertFalse(any("DATAPROBLEEM" in m for m in e.tg.sent))
        kinds = [r[0] for r in e.db.conn.execute("SELECT kind FROM events")]
        self.assertIn("FEESTDAG_SLUITING", kinds)

    def test_normal_day_stale_stays_stale(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        e.step()
        d = datetime(2026, 12, 8, 19, 50, tzinfo=timezone.utc)
        with mock.patch("core.engine.utc_now", return_value=d), \
             mock.patch("core.engine.market.classify", return_value=market.STALE):
            e.step()
        self.assertEqual(e.status, market.STALE)


class RestartTests(unittest.TestCase):
    def test_unclean_restart_alert_once(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()                        # eerste start: geen melding
        self.assertFalse(any("ONVERWACHTE HERSTART" in m for m in e.tg.sent))
        e.startup()                        # START zonder STOP ertussen → melding
        self.assertTrue(any("ONVERWACHTE HERSTART" in m for m in e.tg.sent))
        e.tg.sent.clear()
        e.shutdown("test")
        e.startup()                        # netjes gestopt → geen melding
        self.assertFalse(any("ONVERWACHTE HERSTART" in m for m in e.tg.sent))


class HousekeepingTests(unittest.TestCase):
    def test_prune_and_week_report(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        now = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)
        e.db._x("INSERT INTO signals(ts_utc, action) VALUES(?, 'HOLD')", (iso(now - timedelta(days=200)),))
        e.db._x("INSERT INTO signals(ts_utc, action) VALUES(?, 'BUY')", (iso(now - timedelta(days=200)),))
        e.db._x("INSERT INTO signals(ts_utc, action) VALUES(?, 'HOLD')", (iso(now - timedelta(days=5)),))
        e._housekeeping(now)
        acts = [r[0] for r in e.db.conn.execute("SELECT action FROM signals ORDER BY ts_utc")]
        self.assertEqual(acts, ["BUY", "HOLD"])        # alleen de oude HOLD weg
        e.journal("/trade", "/trade test")
        self.assertIn("Tradedagboek deze week", e.week_report(datetime.now(timezone.utc)))


if __name__ == "__main__":
    unittest.main()
