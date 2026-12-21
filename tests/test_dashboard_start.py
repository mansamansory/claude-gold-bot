"""Opstarttest dashboard + app-bewaker (aanleiding 14-12-2026: dashboard startte niet door cfg["symbol"] en de app
toonde een kale Edge-foutpagina). Deze test start main() van het dashboard echt, met een nagebootste MT5."""
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from tools import dashboard


def fake_mt5():
    m = types.ModuleType("MetaTrader5")
    m.initialize = lambda *a, **k: True
    m.last_error = lambda: (0, "ok")
    m.terminal_info = lambda: types.SimpleNamespace(path=r"C:\Program Files\Pepperstone MetaTrader 5")   # kantoor 1
    m.shutdown = lambda: None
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


class PhoneDataTest(unittest.TestCase):
    def test_leg_and_ai_info(self):
        import sqlite3
        self.assertEqual(dashboard.leg_of("CGB-AI-5f4dc601", True), "AI")
        self.assertEqual(dashboard.leg_of("", False), "handmatig")
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE ai_decisions (id INTEGER PRIMARY KEY, ts_utc TEXT, actie TEXT, vertrouwen REAL, status TEXT, "
                  "reden TEXT, schaduw_r REAL)")
        c.execute("INSERT INTO ai_decisions VALUES (1,'2026-12-14T19:24:08+00:00','SELL',0.8,'instap','x',1.47)")
        info = dashboard.ai_info(c)
        self.assertEqual(info["laatste"]["actie"], "SELL")
        self.assertEqual(info["metingen"]["n"], 1)

    def test_phone_page_has_bot_tab(self):
        html = (Path(dashboard.__file__).with_name("mobile.html")).read_text(encoding="utf-8")
        # eigenaar 21-12-2026: 4 hoofdtabbladen (≤5) met subtabbladen (≤6); botstatus staat onder Account
        import re
        self.assertEqual(re.findall(r'data-p="(\w+)"', html), ["k3", "overzicht", "signalen", "posities", "account"])
        self.assertIn("renderBot", html)
        self.assertIn('id="b-online"', html)
        subs = re.search(r"const SUBS = \{(.*?)\};", html, re.S).group(1)
        for line in subs.strip().splitlines():
            self.assertLessEqual(line.count("[\""), 1 + 6, line)       # max 6 subtabbladen per pagina
        for k in ("k1", "k2"):
            self.assertIn(f'"{k}"', subs)


class ReloadTest(unittest.TestCase):
    def test_stops_when_code_changes(self):
        calls = {"n": 0, "shutdown": False}

        class Srv:
            def shutdown(self):
                calls["shutdown"] = True
        real_stat = Path.stat

        def fake_sleep(s):
            calls["n"] += 1
        with mock.patch.object(Path, "stat", lambda self, *a, **k: type("S", (), {"st_mtime": calls["n"],
                                                                                   "st_mode": real_stat(self).st_mode})()):
            self.assertTrue(dashboard._reload_on_change(Srv(), sleep=fake_sleep))
        self.assertTrue(calls["shutdown"])


class PasswordTest(unittest.TestCase):
    def test_save_keeps_other_secrets_and_requests_restart(self):
        import tempfile
        from tools import dashboard_auth as A
        d = Path(tempfile.mkdtemp())
        (d / "config").mkdir()
        (d / "config" / "secrets.env").write_text("ANDER=1\nDASHBOARD_PASSWORD_HASH=oud\n", encoding="utf-8")
        self.assertIn("Te kort", A.save_password(d, "kort"))
        self.assertEqual(A.save_password(d, "heellangwachtwoord"), "")
        txt = (d / "config" / "secrets.env").read_text(encoding="utf-8")
        self.assertIn("ANDER=1", txt)
        self.assertEqual(txt.count("DASHBOARD_PASSWORD_HASH="), 1)
        self.assertNotIn("heellangwachtwoord", txt)
        self.assertTrue((d / "data" / "DASHBOARD_HERSTART").exists())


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

    def test_reloads_page_after_dashboard_restart(self):
        """Fout 21-12: dashboard viel weg na een uitrol → wachtpagina, en de app laadde daarna de echte pagina niet meer."""
        state = {"up": True, "rounds": 0}
        k, w, calls = self.make(up_after=0)
        k.L.dashboard_running = staticmethod(lambda: state["up"])
        stop = threading.Event()

        def wait(t):
            state["rounds"] += 1
            if state["rounds"] == 1:             # na de eerste ronde valt het dashboard weg …
                state["up"] = False
                k.L.dashboard_running = staticmethod(lambda: state.__setitem__("up", True) or False)
            elif state["rounds"] >= 2:
                k.L.dashboard_running = staticmethod(lambda: True)
            if state["rounds"] >= 3:
                stop.set()
        k.retry.wait = wait
        k.run(stop)
        kinds = [x[0] for x in w.pages]
        self.assertEqual(kinds[0], "url")
        self.assertIn("html", kinds)                                   # wachtpagina getoond
        self.assertEqual(w.pages[-1], ("url", "http://127.0.0.1:8765/?app=1"))   # en daarna weer de echte pagina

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


class OwnerOnlyTest(unittest.TestCase):
    def test_only_own_tailscale_account(self):
        import json as _j
        from types import SimpleNamespace as NS
        from tools.dashboard_auth import TailscaleOwner, allowed_client

        def run(args):
            if args[1] == "status":
                return NS(returncode=0, stdout=_j.dumps({"Self": {"UserID": 111}}), stderr="")
            ip = args[-1]
            uid = 111 if ip == "100.108.13.60" else 999
            return NS(returncode=0, stdout=_j.dumps({"UserProfile": {"ID": uid}}), stderr="")
        own = TailscaleOwner(run=run, exe="tailscale")
        self.assertTrue(allowed_client("100.108.13.60", own))     # eigen telefoon
        self.assertFalse(allowed_client("100.90.1.2", own))       # deelnemer
        self.assertTrue(allowed_client("127.0.0.1", own))         # de pc zelf
        self.assertFalse(allowed_client("192.168.1.20", own))     # wifi
        broken = TailscaleOwner(run=lambda a: NS(returncode=1, stdout="", stderr="x"), exe="tailscale")
        self.assertFalse(allowed_client("100.108.13.60", broken))  # bij twijfel geweigerd
