import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer

from tests.test_dashboard import candles, make_db
from tools import dashboard as dash
from tools.dashboard_auth import MAX_FAILS, Auth, allowed_client, check_password, make_hash


class AuthUnitTests(unittest.TestCase):
    def test_hash(self):
        h = make_hash("geheim-wachtwoord")
        self.assertTrue(h.startswith("pbkdf2$"))
        self.assertTrue(check_password("geheim-wachtwoord", h))
        self.assertFalse(check_password("fout", h))

    def test_allowed_clients(self):
        self.assertTrue(allowed_client("127.0.0.1"))
        self.assertTrue(allowed_client("100.101.102.103"))       # Tailscale
        self.assertFalse(allowed_client("192.168.1.20"))         # andere wifi-apparaten
        self.assertFalse(allowed_client("8.8.8.8"))

    def test_lockout_and_expiry(self):
        t = [1000.0]
        a = Auth(make_hash("juist-wachtwoord"), now=lambda: t[0])
        for _ in range(MAX_FAILS):
            self.assertIsNone(a.login("100.64.0.5", "fout"))
        self.assertIsNone(a.login("100.64.0.5", "juist-wachtwoord"))      # geblokkeerd
        t[0] += 16 * 60
        tok = a.login("100.64.0.5", "juist-wachtwoord")
        self.assertTrue(a.session_ok(tok))
        t[0] += 13 * 3600
        self.assertFalse(a.session_ok(tok))                               # verlopen


class AuthHttpTests(unittest.TestCase):
    def test_login_flow(self):
        src = dash.StaticSource({"M15": candles()})
        auth = Auth(make_hash("juist-wachtwoord"), require_local=True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), dash.make_handler(src, make_db(), auth))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            page = urllib.request.urlopen(base + "/").read().decode()
            self.assertIn("Wachtwoord", page)                            # inlogpagina, niet het dashboard
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + "/api/status")
            self.assertEqual(e.exception.code, 401)
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + "/login", data=b"pw=fout")
            self.assertEqual(e.exception.code, 401)
            op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
            r = op.open(base + "/login", data=urllib.parse.urlencode({"pw": "juist-wachtwoord"}).encode())
            self.assertIn("lightweight-charts", r.read().decode())       # na inloggen: dashboard
            self.assertIn("marktstatus", json.loads(op.open(base + "/api/status").read()))
            self.assertEqual(r.headers.get("X-Frame-Options"), "DENY")
        finally:
            srv.shutdown()

    def test_tailscale_serve_proxy_needs_login(self):
        """Via Tailscale Serve (https) komt alles binnen vanaf 127.0.0.1 → X-Forwarded-For telt: inloggen verplicht,
        alleen eigen apparaten, en push-aanmelden alleen met sessie."""
        src = dash.StaticSource({"M15": candles()})
        auth = Auth(make_hash("juist-wachtwoord"))                    # pc zelf zonder inloggen
        srv = ThreadingHTTPServer(("127.0.0.1", 0), dash.make_handler(src, make_db(), auth,
                                                                      owner_check=lambda ip: ip == "100.70.0.9"))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def get(path, hdr):
            return urllib.request.urlopen(urllib.request.Request(base + path, headers=hdr))
        try:
            self.assertIn("marktstatus", json.loads(get("/api/status", {}).read()))       # pc zelf: direct
            with self.assertRaises(urllib.error.HTTPError) as e:
                get("/api/status", {"X-Forwarded-For": "100.70.0.9"})
            self.assertEqual(e.exception.code, 401)                                        # eigen iPhone: eerst inloggen
            with self.assertRaises(urllib.error.HTTPError) as e:
                get("/api/status", {"X-Forwarded-For": "100.80.1.1"})
            self.assertEqual(e.exception.code, 403)                                        # ander tailnet-apparaat
            with self.assertRaises(urllib.error.HTTPError) as e:
                get("/api/status", {"Tailscale-User-Login": "x@y"})
            self.assertEqual(e.exception.code, 403)                                        # proxy zonder adres
            self.assertEqual(get("/sw.js", {"X-Forwarded-For": "100.70.0.9"}).status, 200)
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(base + "/api/push/abonneer", data=b"{}",
                                                              headers={"X-Forwarded-For": "100.70.0.9"}))
            self.assertEqual(e.exception.code, 401)
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
