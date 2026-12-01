import lzma
import struct
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tools import export_dukascopy as dk


def bi5(rows):
    raw = b"".join(struct.pack(">IIIIIf", *r) for r in rows)
    return lzma.compress(raw, format=lzma.FORMAT_ALONE)


class TestDukascopy(unittest.TestCase):
    def test_url_month_zero_based(self):
        self.assertIn("/XAUUSD/2025/00/07/", dk.url_for("XAUUSD", date(2025, 1, 7)))

    def test_parse_skips_zero_volume(self):
        data = bi5([(0, 2650000, 2651000, 2649000, 2652000, 1.5), (60, 1, 1, 1, 1, 0.0)])
        rows = dk.parse(data, date(2025, 1, 7), 1000.0)
        self.assertEqual(len(rows), 1)
        ts, o, h, l, c, v = rows[0]
        self.assertEqual(ts, "2025-01-07T00:00:00+00:00")
        self.assertEqual((o, h, l, c), (2650.0, 2652.0, 2649.0, 2651.0))

    def test_export_resume_and_sanity(self):
        good = bi5([(0, 2650000, 2651000, 2649000, 2652000, 1.0)])
        bad = bi5([(0, 26, 26, 26, 26, 1.0)])
        calls = []

        def fetcher(url):
            calls.append(url)
            return bad if "/02/" in url else good
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            p = dk.export_year("XAUUSD", 2025, folder, date(2025, 1, 3), fetcher, pause=0, sleep=lambda x: None)
            lines = p.read_text().splitlines()
            self.assertEqual(lines[0], "open_utc,open,high,low,close,tick_volume")
            self.assertEqual(len(lines), 3)            # 1 en 3 jan; 2 jan afgekeurd
            n = len(calls)
            dk.export_year("XAUUSD", 2025, folder, date(2025, 1, 3), fetcher, pause=0, sleep=lambda x: None)
            self.assertEqual(len(calls), n)            # hervatten: niets opnieuw (behalve na laatste dag)

    def test_failing_day_is_skipped_and_logged(self):
        good = bi5([(0, 2650000, 2651000, 2649000, 2652000, 1.0)])

        def fetcher(url):
            if "/00/02/" in url:
                raise dk.FetchError("HTTP 503")
            return good
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            p = dk.export_year("XAUUSD", 2025, folder, date(2025, 1, 3), fetcher, pause=0, sleep=lambda x: None)
            self.assertEqual(len(p.read_text().splitlines()), 3)
            self.assertIn("2025-01-02", (folder / "dukascopy_XAUUSD_2025_mislukt.txt").read_text())
            # tweede run: mislukte dag wordt hersteld, lijst verdwijnt
            p = dk.export_year("XAUUSD", 2025, folder, date(2025, 1, 3), lambda u: good, pause=0, sleep=lambda x: None)
            self.assertEqual(len(p.read_text().splitlines()), 4)
            self.assertFalse((folder / "dukascopy_XAUUSD_2025_mislukt.txt").exists())

    def test_many_failures_stop(self):
        def fetcher(url):
            raise dk.FetchError("URLError: geen verbinding")
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(dk.FetchError):
                dk.export_year("XAUUSD", 2025, Path(t), date(2025, 1, 31), fetcher, pause=0, sleep=lambda x: None)

    def test_cooldown_then_recovers(self):
        good = bi5([(0, 2650000, 2651000, 2649000, 2652000, 1.0)])
        state = {"n": 0}
        pauses = []

        def fetcher(url):
            state["n"] += 1
            if 2 <= state["n"] <= 4:
                raise dk.FetchError("WinError 10060")
            return good
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            p = dk.export_year("XAUUSD", 2025, folder, date(2025, 1, 6), fetcher, pause=0,
                               cooldown=300, sleep=pauses.append)
            self.assertIn(300, pauses)                      # afkoelpauze genomen
            self.assertEqual(len(p.read_text().splitlines()), 1 + 5)   # 1,2,3,5,6 jan (4 = zaterdag)

    def test_preflight(self):
        good = bi5([(0, 2650000, 2651000, 2649000, 2652000, 1.0)])
        self.assertTrue(dk.preflight(lambda u: good))
        self.assertFalse(dk.preflight(lambda u: (_ for _ in ()).throw(dk.FetchError("SSL CERTIFICATE_VERIFY_FAILED"))))
        state = {"n": 0}

        def flaky(u):
            state["n"] += 1
            if state["n"] < 3:
                raise dk.FetchError("HTTP 503 Service Unavailable")
            return good
        waits = []
        self.assertTrue(dk.preflight(flaky, cooldown=300, sleep=waits.append))
        self.assertEqual(waits, [300, 300])


if __name__ == "__main__":
    unittest.main()
