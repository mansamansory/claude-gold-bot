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


class TpMeldingTest(unittest.TestCase):
    def test_tp_push_alleen_nieuw(self):
        class Src:
            deals = [{"id": "K1-1", "kantoor": "K1", "side": "BUY", "volume": 0.05, "prijs": 3600.0, "winst": 25.0, "tijd": "10:00"}]
            def tp_deals(self):
                return list(self.deals)
        src, sent = Src(), []
        with tempfile.TemporaryDirectory() as d:
            root, sp = Path(d), Path(d) / "tp.json"
            self.assertEqual(dash.tp_check(src, root, sp, push=sent.append), [])      # eerste keer: niets afspelen
            self.assertEqual(sent, [])
            src.deals.append({"id": "K1-2", "kantoor": "K1", "side": "SELL", "volume": 0.05, "prijs": 3590.0,
                              "winst": 30.0, "tijd": "10:05"})
            (root / "data" / "k2").mkdir(parents=True)
            (root / "data" / "k2" / "snapshot.json").write_text(json.dumps({"verbonden": True, "gesloten": [
                {"ticket": 9, "deal": 99, "reden": "TP", "side": "BUY", "volume": 0.01, "prijs": 3700.0, "winst": 16.0,
                 "tijd_utc": "2026-12-21T10:00:00+00:00"}]}))
            new = dash.tp_check(src, root, sp, push=sent.append)
            self.assertEqual(sorted(x["id"] for x in new), ["K1-2", "K2-99"])
            self.assertEqual(len(sent), 2)
            self.assertIn("💰 TP geraakt", sent[0]["title"])
            self.assertEqual(dash.tp_check(src, root, sp, push=sent.append), [])      # niet dubbel
            self.assertEqual(len(dash.tp_lijst(sp)), 2)


class DashboardPinTest(unittest.TestCase):
    def test_dashboard_pinned_to_kantoor1_terminal(self):
        class M:
            TIMEFRAME_M1 = TIMEFRAME_M5 = TIMEFRAME_M15 = TIMEFRAME_H1 = TIMEFRAME_H4 = TIMEFRAME_D1 = 0
            def __init__(self, p): self.p, self.kw, self.down = p, None, False
            def initialize(self, **kw): self.kw = kw; return True
            def terminal_info(self): return NS(path=self.p)
            def shutdown(self): self.down = True
            def last_error(self): return (0, "")
        pep = r"C:\Program Files\Pepperstone MetaTrader 5\terminal64.exe"
        m = M(r"C:\Program Files\Pepperstone MetaTrader 5")
        dash.MT5Source("XAUUSD", 1, terminal_path=pep, mt5=m)
        self.assertEqual(m.kw, {"path": pep})
        m2 = M(r"C:\MT5-ReadOnly")
        with self.assertRaises(RuntimeError):
            dash.MT5Source("XAUUSD", 1, terminal_path=pep, mt5=m2)
        self.assertTrue(m2.down)
