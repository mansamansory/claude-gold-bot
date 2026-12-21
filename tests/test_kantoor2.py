"""Kantoor 2 (FTMO) — meekijker en dashboard-API (alleen lezen)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

from tools import dashboard as dash
from tools import kantoor2_monitor as mon


class FakeMT5:
    def __init__(self, path):
        self.path, self.calls = path, []

    def initialize(self, **kw):
        self.calls.append(("init", kw))
        return True

    def last_error(self):
        return (0, "")

    def terminal_info(self):
        return NS(path=self.path, trade_allowed=True)

    def account_info(self):
        self.calls.append("account")
        return NS(login=1, server="FTMO-Demo", balance=100000.0, equity=100050.0, currency="USD", trade_mode=0, profit=50.0)

    def positions_get(self):
        return [NS(ticket=7, type=0, volume=0.01, symbol="XAUUSD", price_open=3600.0, sl=3500.0, tp=3700.0,
                   price_current=3650.0, profit=50.0, swap=-1.0, magic=2028661, time=1797840000)]

    def history_deals_get(self, a, b):
        return [NS(position_id=5, entry=0, type=0, volume=0.01, symbol="XAUUSD", price=3500.0, profit=0.0, swap=0.0,
                   commission=0.0, magic=2028661, time=1797700000),
                NS(position_id=5, entry=1, type=1, volume=0.01, symbol="XAUUSD", price=3550.0, profit=50.0, swap=-2.0,
                   commission=0.0, magic=2028661, time=1797800000)]

    def shutdown(self):
        self.calls.append("shutdown")

    # geen order_send: de meekijker mag nooit handelen
    def order_send(self, *a, **k):
        raise AssertionError("kantoor-2-meekijker mag nooit een order sturen")


class MonitorTest(unittest.TestCase):
    def test_reads_only_ftmo_terminal(self):
        m = FakeMT5(str(mon.TERMINAL.parent))
        s = mon.snapshot(m)
        self.assertTrue(s["verbonden"])
        self.assertEqual(m.calls[0][1]["path"], str(mon.TERMINAL))
        self.assertEqual(s["posities"][0]["robot"], "K2_GroteBar")
        self.assertEqual(s["totaal"], {"n": 1, "winst": 48.0, "n_winst": 1, "n_verlies": 0})
        self.assertEqual(s["gesloten"][0]["side"], "BUY")            # uitgang SELL = gesloten koop
        self.assertIn("shutdown", m.calls)

    def test_wrong_terminal_reads_nothing(self):
        m = FakeMT5(r"C:\Program Files\Pepperstone MetaTrader 5")
        s = mon.snapshot(m)
        self.assertFalse(s["verbonden"])
        self.assertNotIn("account", m.calls)
        self.assertIn("verkeerde terminal", s["fout"])


class ApiTest(unittest.TestCase):
    def test_api_kantoor2(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertFalse(dash.api_kantoor2(root)["verbonden"])
            (root / "data" / "k2").mkdir(parents=True)
            snap = mon.snapshot(FakeMT5(str(mon.TERMINAL.parent)))
            (root / "data" / "k2" / "snapshot.json").write_text(json.dumps(snap))
            r = dash.api_kantoor2(root)
            self.assertTrue(r["verbonden"])
            self.assertLess(r["leeftijd_s"], 60)
            self.assertIn("tijd", r["posities"][0])


if __name__ == "__main__":
    unittest.main()
