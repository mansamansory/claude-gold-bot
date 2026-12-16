"""Nieuws-verrassingen bijhouden: kalender → uitkomst (BLS) → goudreactie. Alleen meten."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.models import Candle
from data.db import Database
from news.feed import Event
from news.macro_surprise import MacroLogger, bls_value, macro_lines, parse_number

UTC = timezone.utc
T = datetime(2026, 12, 4, 13, 30, tzinfo=UTC)          # banenrapport vrijdag 08:30 NY


def bls(series_vals):
    return {"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"seriesID": "x", "data": [
        {"year": str(y), "period": f"M{m:02d}", "value": str(v)} for (y, m), v in series_vals]}]}}


class FakeBroker:
    def __init__(self, ok=True):
        self.ok = ok

    def candles_range(self, tf, a, b):
        if not self.ok:
            raise RuntimeError("klok niet geverifieerd")
        out, p = [], 4000.0
        t = a
        while t < b:
            if t >= T:
                p -= 0.2                                   # goud zakt na het cijfer
            out.append(Candle(t, p, p, p, p, 0))
            t += timedelta(minutes=1)
        return out


class MacroTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.calls = []

        def fetch(url):
            self.calls.append(url)
            if "CES0000000001" in url:
                return bls([((2026, 11), 159250), ((2026, 10), 159050), ((2026, 9), 158900)])
            return {}
        self.m = MacroLogger(self.db, {}, fetch=fetch)
        self.ev = [Event(T, "Non-Farm Employment Change", "USD", "High", "150K", "120K"),
                   Event(T, "ISM Services PMI", "USD", "High", "52.1", "51.0"),
                   Event(T, "German ZEW", "EUR", "High", "", "")]

    def test_parse_and_bls(self):
        self.assertEqual(parse_number("150K"), 150.0)
        self.assertEqual(parse_number("0.3%"), 0.3)
        self.assertEqual(parse_number("-1,200K"), -1200.0)
        self.assertIsNone(parse_number(""))
        raw = bls([((2026, 11), 310.0), ((2026, 10), 309.07)])
        self.assertEqual(bls_value(raw, "pct", 2026, 11), 0.3)
        self.assertIsNone(bls_value(raw, "pct", 2026, 12))          # maand nog niet gepubliceerd
        self.assertEqual(bls_value(bls([((2026, 11), 4.3)]), "niveau", 2026, 11), 4.3)

    def test_full_cycle(self):
        self.assertEqual(self.m.record(self.ev), 2)                 # alleen USD High
        self.m.step(T - timedelta(minutes=10), FakeBroker(), self.ev)
        self.assertEqual(self.calls, [])                            # vóór publicatie niets ophalen
        self.m.step(T + timedelta(minutes=3), FakeBroker(), self.ev)
        row = self.db.conn.execute("SELECT actual, verwachting, verrassing, bron FROM macro_events WHERE title LIKE "
                                   "'Non-Farm%'").fetchone()
        self.assertEqual(row[:3], (200.0, 150.0, 50.0))
        self.assertEqual(len(self.calls), 1)                        # ISM heeft geen BLS-reeks
        self.m.step(T + timedelta(minutes=62), FakeBroker(), self.ev)
        p0, r5, r15, r60, st = self.db.conn.execute("SELECT p_voor, r5, r15, r60, status FROM macro_events WHERE "
                                                    "title LIKE 'Non-Farm%'").fetchone()
        self.assertEqual(p0, 4000.0)
        self.assertLess(r5, 0)
        self.assertLess(r60, r15)
        self.assertEqual(st, "klaar")
        self.assertEqual(self.db.conn.execute("SELECT status FROM macro_events WHERE title LIKE 'ISM%'").fetchone()[0],
                         "klaar")
        self.assertTrue(any("Nieuws-verrassingen" in x for x in macro_lines(self.db.conn)))

    def test_retry_when_prices_or_bls_not_ready(self):
        calls = []
        m = MacroLogger(self.db, {"max_pogingen_uitkomst": 2}, fetch=lambda u: calls.append(u) or {})
        m.record(self.ev)
        m.step(T + timedelta(minutes=3), FakeBroker(False), self.ev)
        m.step(T + timedelta(minutes=10), FakeBroker(False), self.ev)
        m.step(T + timedelta(minutes=62), FakeBroker(False), self.ev)
        st = self.db.conn.execute("SELECT actual, p_voor, pogingen, status FROM macro_events WHERE title LIKE "
                                  "'Non-Farm%'").fetchone()
        self.assertEqual(st, (None, None, 2, "wacht"))              # max 2 pogingen, koersen nog niet
        m.step(T + timedelta(minutes=80), FakeBroker(True), self.ev)
        self.assertEqual(self.db.conn.execute("SELECT status FROM macro_events WHERE title LIKE 'Non-Farm%'")
                         .fetchone()[0], "klaar")
        self.assertEqual(len(calls), 2)

    def test_forecast_update_before_release(self):
        self.m.record(self.ev)
        self.m.record([Event(T, "Non-Farm Employment Change", "USD", "High", "175K", "120K")])
        self.assertEqual(self.db.conn.execute("SELECT verwachting FROM macro_events WHERE title LIKE 'Non-Farm%'")
                         .fetchone()[0], 175.0)


class EngineMacroTest(unittest.TestCase):
    def test_engine_records_usd_high_events_without_network(self):
        from datetime import datetime as dt
        from news.feed import NewsSnapshot
        from tests.test_core import make_engine
        e, b = make_engine("SIGNAL_ONLY")
        self.assertIsNotNone(e.macro)                               # staat aan in de echte instellingen
        calls = []
        e.macro.fetch = lambda url: calls.append(url) or {}

        class News:
            def relevant_events(self):
                return [Event(dt.now(timezone.utc) - timedelta(minutes=5), "CPI m/m", "USD", "High", "0.3%", "0.2%")]

            def snapshot(self):
                return NewsSnapshot()

            def blackout(self, now):
                return None

            def sentiment(self, now, hours=6):
                return 0.0, 0

            def next_event(self, now):
                return None
            start = stop = lambda self: None
        e.news = News()
        e.startup()
        e.step()
        row = e.db.conn.execute("SELECT title, verwachting FROM macro_events").fetchone()
        self.assertEqual(row, ("CPI m/m", 0.3))
        self.assertEqual(len(calls), 1)                             # uitkomst opgevraagd (nep), niet het internet


if __name__ == "__main__":
    unittest.main()


class FredTest(unittest.TestCase):
    """Uitbreiding 16-12-2026: detailhandel en PPI via FRED (CSV)."""

    def test_fred_value(self):
        from news.macro_surprise import fred_value
        csv = "observation_date,RSAFS\n2026-09-01,700000\n2026-10-01,707000\n2026-11-01,.\n"
        self.assertEqual(fred_value(csv, "pct", 2026, 10), 1.0)
        self.assertIsNone(fred_value(csv, "pct", 2026, 11))          # nog niet gepubliceerd
        self.assertIsNone(fred_value("", "pct", 2026, 10))
