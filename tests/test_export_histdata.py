"""EURUSD via HistData (16-12-2026): sleutel van de pagina halen en EST → UTC omzetten."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from tools import export_histdata as eh


class HistDataTest(unittest.TestCase):
    def test_token(self):
        html = '<form><input type="hidden" name="tk" id="tk" value="abc123"><input id="x" value="no"></form>'
        self.assertEqual(eh.token(html), "abc123")
        self.assertEqual(eh.token('<input value="zz" id="tk" />'), "zz")
        self.assertIsNone(eh.token("<html></html>"))

    def test_convert_new_york_to_utc(self):
        rows = eh.convert("20150101 170000;1.2101;1.2110;1.2100;1.2105;0\nkapot\n20150702 235900;1.2;1.3;1.1;1.25;3")
        self.assertEqual(rows[0], "2015-01-01 22:00:00+00:00,1.2101,1.211,1.21,1.2105,0")      # winter: +5 u
        self.assertEqual(rows[1], "2015-07-03 03:59:00+00:00,1.2,1.3,1.1,1.25,3")             # zomer: +4 u

    def test_save_year(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("DAT_ASCII_EURUSD_M1_2015.csv", "\n".join(f"20150105 {h:02d}{m:02d}00;1.1;1.2;1.0;1.15;0"
                                                                for h in range(24) for m in range(60)))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "histdata_EURUSD_M1_2015.csv"
            self.assertEqual(eh.save_year(buf.getvalue(), p), 1440)
            self.assertTrue(p.read_text().startswith("open_utc,open,high,low,close,tick_volume\n2015-01-05 05:00:00+00:00"))

    def test_research_prefers_histdata(self):
        from research.ronde20_dollar import eur_files
        with tempfile.TemporaryDirectory() as d:
            for n in ("dukascopy_EURUSD_M1_2015.csv", "histdata_EURUSD_M1_2015.csv", "dukascopy_EURUSD_M1_2026.csv"):
                (Path(d) / n).write_text("x")
            self.assertEqual([f.name for f in eur_files(d)], ["histdata_EURUSD_M1_2015.csv", "dukascopy_EURUSD_M1_2026.csv"])
