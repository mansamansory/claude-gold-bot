"""Dollar-data koppelen: EURUSD in de gratis Dukascopy-downloader + waakhondvlag EXPORT_DOLLAR."""
import lzma
import struct
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from tools import export_dukascopy as dk
from tools import watchdog as wd


class DollarDataTest(unittest.TestCase):
    def test_eurusd_parsed_with_five_decimals(self):
        rec = struct.pack(">IIIIIf", 60, 108512, 108530, 108490, 108555, 12.0)
        rows = dk.parse(lzma.compress(rec), date(2024, 3, 4), dk.DIVISOR["EURUSD"])
        self.assertEqual(rows[0][1], 1.08512)
        lo, hi = dk.PLAUSIBLE["EURUSD"]
        self.assertTrue(lo < rows[0][1] < hi)

    def test_klaarbestand_written(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(dk, "_run", return_value=0), \
                mock.patch.object(dk, "Path") as P:
            P.return_value.resolve.return_value.parent.parent.__truediv__.return_value.__truediv__.return_value = Path(d) / "K"
            self.assertEqual(dk.main(["EURUSD", "--klaarbestand", "K"]), 0)
            self.assertEqual((Path(d) / "K").read_text(), "OK")

    def test_watchdog_flag_and_done_message(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "data").mkdir()
            sent = []
            with mock.patch.object(wd, "ROOT", root), mock.patch.object(wd, "telegram", sent.append), \
                    mock.patch.object(wd, "log", lambda *a: None), mock.patch.object(wd.subprocess, "Popen") as pop:
                self.assertEqual(wd.export_dollar(), "")                     # geen vlag: niets
                (root / "data" / "EXPORT_DOLLAR").write_text("")
                self.assertEqual(wd.export_dollar(), "gestart")
                self.assertFalse((root / "data" / "EXPORT_DOLLAR").exists())  # vlag eenmalig
                (root / "data" / "DOLLAR_KLAAR").write_text("OK")
                self.assertIn("Dollar-data", wd.export_dollar())
                self.assertTrue(sent and "EURUSD" in sent[0])
                _ = pop


if __name__ == "__main__":
    unittest.main()
