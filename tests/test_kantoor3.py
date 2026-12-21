import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

from core.alleen_lezen import AlleenLezen
from tools import dashboard as dash
from tools import kantoor3_lezer as k3


class FakeMT5:
    TIMEFRAME_H4 = 16388

    def __init__(self):
        self.calls = []

    def initialize(self, *a, **kw): self.calls.append(("init", kw)); return True
    def order_send(self, req): raise AssertionError("mag nooit bereikt worden")
    def account_info(self):
        return NS(login=12345678, server="FusionMarkets-Live", balance=1000.0, equity=1012.5, margin=20.0, margin_free=992.5,
                  margin_level=5062.5, profit=12.5, currency="USD", leverage=500, trade_mode=2)
    def symbol_info_tick(self, s): return NS(bid=3650.0, ask=3650.2, time=int(datetime.now(timezone.utc).timestamp()) + 7200)
    def positions_get(self):
        return [NS(ticket=1, symbol="XAUUSD", type=0, volume=0.02, price_open=3640.0, sl=3630.0, tp=3670.0,
                   price_current=3650.0, profit=20.0, swap=-0.5, comment="breakout telefoon", reason=1, time=1797850000)]
    def orders_get(self): return []
    def history_deals_get(self, a, b):
        return [NS(ticket=10, position_id=0, symbol="", type=2, entry=0, volume=0, price=0, profit=1000.0, swap=0, commission=0,
                   fee=0, reason=0, comment="storting", time=1797000000),
                NS(ticket=11, position_id=5, symbol="XAUUSD", type=1, entry=1, volume=0.01, price=3600.0, profit=-7.5, swap=0,
                   commission=0, fee=0, reason=4, comment="[sl 3600.00]", time=1797100000)]


class AlleenLezenTest(unittest.TestCase):
    def test_write_functions_are_blocked(self):
        m = AlleenLezen(FakeMT5())
        for naam in ("order_send", "order_check", "symbol_select", "login", "market_book_add"):
            with self.assertRaises(PermissionError):
                getattr(m, naam)
        with self.assertRaises(PermissionError):
            m.iets = 1

    def test_initialize_never_switches_account(self):
        f = FakeMT5(); m = AlleenLezen(f)
        m.initialize(path="x", login=1, password="p", server="s")
        self.assertNotIn("password", f.calls[0][1]); self.assertNotIn("login", f.calls[0][1])


class LezerTest(unittest.TestCase):
    def test_snapshot_contents(self):
        now = datetime.now(timezone.utc)
        s = k3.lees(AlleenLezen(FakeMT5()), None, k3.Klok(), now)
        self.assertTrue(s["alleen_lezen"]); self.assertTrue(s["account"]["live"])
        self.assertEqual(s["account"]["login_kort"], "…678")
        self.assertEqual(s["server_offset_uur"], 2)
        self.assertEqual(s["posities"][0]["notitie"], "breakout telefoon")
        self.assertEqual(s["posities"][0]["bron"], "telefoon")
        self.assertEqual(s["gesloten"][0]["reden"], "SL"); self.assertEqual(s["gesloten"][0]["notitie"], "")
        self.assertEqual([p["saldo"] for p in s["saldo_punten"]], [1000.0, 992.5])
        self.assertTrue(any(n["tekst"] == "breakout telefoon" for n in s["notities"]))


class DashboardK3Test(unittest.TestCase):
    def test_no_orders_for_k3(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(dash.handel_verzoek(Path(d), {"soort": "open", "side": "BUY", "lot": 0.01, "sl_usd": 10,
                                                            "kantoor": "k3"}))
            self.assertIsNone(dash.handel_verzoek(Path(d), {"soort": "sluit", "ticket": 1, "kantoor": "k3"}))
            self.assertFalse((Path(d) / "handel").exists())

    def test_api_reads_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "data" / "k3").mkdir(parents=True)
            (Path(d) / "data" / "k3" / "snapshot.json").write_text(json.dumps(
                {"verbonden": True, "posities": [{"tijd_utc": "2026-12-21T10:00:00+00:00"}]}))
            r = dash.api_kantoor3(Path(d))
            self.assertTrue(r["verbonden"]); self.assertIn("nl_ts", r["posities"][0])
            self.assertFalse(dash.api_kantoor3(Path(d) / "x")["verbonden"])

    def test_page_has_no_trade_controls(self):
        html = (Path(dash.__file__).parent / "mobile.html").read_text(encoding="utf-8")
        sec = html[html.index('id="pg-k3"'):html.index("<!-- ============ 1 OVERZICHT")]
        self.assertNotIn("Handel.", sec); self.assertNotIn("<button", sec)
        self.assertIn("body.pg-k3 #handelbar", html)


if __name__ == "__main__":
    unittest.main()


class HtmlBalansTest(unittest.TestCase):
    def test_every_page_section_has_balanced_divs(self):
        import re
        html = (Path(dash.__file__).parent / "mobile.html").read_text(encoding="utf-8")
        for sec in re.findall(r'<section class="page[^"]*" id="(pg-\w+)">(.*?)</section>', html, re.S):
            self.assertEqual(sec[1].count("<div"), sec[1].count("</div>"), sec[0])


class StortenTest(unittest.TestCase):
    def test_deposit_page_only_links_out(self):
        html = (Path(dash.__file__).parent / "mobile.html").read_text(encoding="utf-8")
        sec = html[html.index('id="s-account-storten"'):html.index('id="s-account-app"')]
        self.assertNotIn("<input", sec); self.assertNotIn("<form", sec)
        self.assertIn('Object.freeze({ fusion: "https://fusionmarkets.com/', html)

    def test_lezer_records_deposits(self):
        s = k3.lees(AlleenLezen(FakeMT5()), None, k3.Klok(), datetime.now(timezone.utc))
        self.assertEqual([x["bedrag"] for x in s["stortingen"]], [1000.0])
