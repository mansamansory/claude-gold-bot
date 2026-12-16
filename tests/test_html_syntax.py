"""Eigenaar 16-12 17:25 'De app werkt niet meer': een JS-syntaxfout in mobile.html brak de hele telefoonpagina.
Deze test controleert alle inline scripts van de pagina's met node --check (overgeslagen als node ontbreekt)."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["tools/dashboard.html", "tools/mobile.html"]


@unittest.skipUnless(shutil.which("node"), "node niet beschikbaar")
class HtmlScriptSyntaxTest(unittest.TestCase):
    def test_inline_scripts_parse(self):
        for page in PAGES:
            src = (ROOT / page).read_text(encoding="utf-8")
            for i, js in enumerate(re.findall(r"<script>(.*?)</script>", src, re.S)):
                with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
                    f.write(js)
                r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
                Path(f.name).unlink()
                self.assertEqual(r.returncode, 0, f"{page} script {i}: {r.stderr[:400]}")


class EquityCurveOrderTest(unittest.TestCase):
    def test_sorted_unique(self):
        from datetime import datetime, timedelta, timezone
        from tools.dashboard import api_equity
        t0 = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)

        class Src:
            def deal_history(self, days):
                return [(t0 + timedelta(hours=1), 5.0), (t0, 1.0), (t0, 2.0)]
        out = api_equity(Src())
        times = [p["time"] for p in out]
        self.assertEqual(times, sorted(set(times)))
        self.assertEqual(out[-1]["value"], 8.0)


class MeldingenTest(unittest.TestCase):
    """Eigenaar 16-12 18:06: instapmeldingen met richting, zone, SL, TP, venster en trend."""

    def test_api_meldingen(self):
        import json
        import sqlite3
        from datetime import datetime, timedelta, timezone
        from tools.dashboard import api_meldingen
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE orders(client_id TEXT, ts_utc TEXT, side TEXT, volume REAL, sl REAL, tp REAL, status TEXT,"
                  " ticket INT, price REAL, filled_price REAL)")
        c.execute("CREATE TABLE state(key TEXT, value TEXT)")
        c.execute("INSERT INTO state VALUES('live_trend', ?)", (json.dumps({"kort": "NEER", "middellang": "OP", "laatste_tick_utc": "2026-12-16T17:00:00+00:00"}),))
        now = datetime(2026, 12, 16, 17, 0, tzinfo=timezone.utc)
        c.execute("INSERT INTO orders VALUES('CGB-AI-ab12', ?, 'SELL', 0.02, 3620, 3580, 'FILLED', 1, 3600, 3600)",
                  ((now - timedelta(minutes=5)).isoformat(),))
        c.execute("INSERT INTO orders VALUES('CGB-G1-cd34', ?, 'BUY', 0.02, 3580, 3640, 'FILLED', 2, 3600, 3600)",
                  ((now - timedelta(minutes=40)).isoformat(),))
        c.execute("INSERT INTO orders VALUES('CGB-AI-xx', ?, 'BUY', 0.02, 3580, 3640, 'REJECTED', 0, 0, NULL)",
                  (now.isoformat(),))
        ms = api_meldingen(c, now)
        self.assertEqual([m["id"] for m in ms], ["CGB-AI-ab12", "CGB-G1-cd34"])
        a, g = ms
        self.assertEqual((a["poot"], a["richting"], a["zone"], a["sl"], a["tp"], a["rr"]), ("AI", "SELL", [3600, 3605], 3620, 3580, 1.0))
        self.assertEqual((a["tijd"], a["geldig_tot"], a["geldig"], a["tegen_trend"]), ("17:55", "18:10", True, True))
        self.assertFalse(g["geldig"])
        self.assertEqual(g["zone"], [3595.0, 3600.0])
        self.assertIn("ONBEWEZEN", a["label"])

    @unittest.skipUnless(shutil.which("node"), "node niet beschikbaar")
    def test_js_syntax(self):
        r = subprocess.run(["node", "--check", str(ROOT / "tools" / "meldingen.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run(["node", "--check", str(ROOT / "tools" / "sw.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
