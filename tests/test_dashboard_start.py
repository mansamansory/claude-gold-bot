"""Opstarttest dashboard + app-bewaker (aanleiding 14-12-2026: dashboard startte niet door cfg["symbol"] en de app
toonde een kale Edge-foutpagina). Deze test start main() van het dashboard echt, met een nagebootste MT5."""
import sys
import threading
import types
import unittest
from unittest import mock

from tools import dashboard


def fake_mt5():
    m = types.ModuleType("MetaTrader5")
    m.initialize = lambda *a, **k: True
    m.last_error = lambda: (0, "ok")
    for i, tf in enumerate(("M1", "M5", "M15", "H1", "H4", "D1")):
        setattr(m, f"TIMEFRAME_{tf}", i)
    return m


class DashboardStartTest(unittest.TestCase):
    def test_main_starts_with_real_settings(self):
        """main() moet met de ECHTE config/settings.json tot aan serve_forever komen."""
        made = {}

        class Srv:
            def __init__(self, addr, handler):
                made["addr"] = addr

            def serve_forever(self):
                made["served"] = True

        with mock.patch.dict(sys.modules, {"MetaTrader5": fake_mt5()}), \
                mock.patch.object(dashboard, "ThreadingHTTPServer", Srv), \
                mock.patch.object(dashboard, "ensure_library", lambda: True), \
                mock.patch.object(sys, "argv", ["dashboard.py", "--geen-browser"]):
            self.assertEqual(dashboard.main(), 0)
        self.assertTrue(made.get("served"))
        self.assertEqual(made["addr"][1], 8765)

    def test_source_args_from_broker_block(self):
        self.assertEqual(dashboard.source_args({"broker": {"symbol": "XAUUSD", "magic_number": 7}}), ("XAUUSD", 7))


class KeeperTest(unittest.TestCase):
    def make(self, up_after=None):
        from tools.app import DashboardKeeper
        calls = {"n": 0, "started": 0}

        class FakeL:
            @staticmethod
            def dashboard_running():
                calls["n"] += 1
                return up_after is not None and calls["n"] > up_after

            @staticmethod
            def start_dashboard(open_browser):
                calls["started"] += 1

            @staticmethod
            def dashboard_error_tail():
                return "KeyError: 'symbol'"

        class Win:
            def __init__(self):
                self.pages = []

            def load_html(self, h):
                self.pages.append(("html", h))

            def load_url(self, u):
                self.pages.append(("url", u))
        w = Win()
        return DashboardKeeper(w, "http://127.0.0.1:8765/?app=1", FakeL, sleep=lambda s: None, wait_s=2), w, calls

    def test_starts_dashboard_then_shows_it(self):
        k, w, calls = self.make(up_after=2)
        stop = threading.Event()
        k.retry.wait = lambda t: stop.set()            # één ronde
        k.run(stop)
        self.assertEqual(calls["started"], 1)
        self.assertIn("gestart", w.pages[0][1])          # eerst laadscherm, geen Edge-foutpagina
        self.assertEqual(w.pages[-1], ("url", "http://127.0.0.1:8765/?app=1"))

    def test_failure_shows_reason_and_retry_button(self):
        k, w, calls = self.make(up_after=None)
        stop = threading.Event()
        k.retry.wait = lambda t: stop.set()
        k.run(stop)
        kind, page = w.pages[-1]
        self.assertEqual(kind, "html")
        self.assertIn("KeyError", page)
        self.assertIn("Opnieuw proberen", page)


if __name__ == "__main__":
    unittest.main()
