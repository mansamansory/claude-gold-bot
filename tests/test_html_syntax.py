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
