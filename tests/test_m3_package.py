import hashlib
import json
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

from tools import hub as H
from tools import make_package as MP
from tools import updater as U


def make_zip(path: Path, files: dict) -> None:
    with zipfile.ZipFile(path, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)


class UpdaterTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "config").mkdir()
        (self.root / "data").mkdir()
        (self.root / "VERSION").write_text("1.2.0")
        (self.root / "config" / "secrets.env").write_text("MT5_PASSWORD=mijngeheim\n")
        (self.root / "data" / "bot.sqlite").write_text("db")
        (self.root / "config" / "settings.json").write_text(json.dumps(
            {"risk": {"risk_per_trade_pct": 0.5}, "deelnemen": {"enabled": True, "hub_url": "http://hub:8790"},
             "broker": {"terminal_path": r"C:\MT5\terminal64.exe"}, "mode": "AUTO_DEMO"}))
        (self.root / "Claude Gold Bot.exe").write_bytes(b"oud")

    def test_versions_and_names(self):
        self.assertGreater(U.vtuple("1.10.0"), U.vtuple("1.9.9"))
        self.assertIsNone(U.safe_name("../evil.py"))
        self.assertIsNone(U.safe_name("C:/Windows/x.dll"))
        self.assertIsNone(U.safe_name("Claude-Gold-Bot/../x"))
        self.assertEqual(U.safe_name("Claude-Gold-Bot/core/engine.py"), "core/engine.py")

    def test_apply_zip_protects_user_files_and_merges_settings(self):
        z = self.root / "u.zip"
        make_zip(z, {"Claude-Gold-Bot/core/engine.py": "nieuw", "Claude-Gold-Bot/config/secrets.env": "MT5_PASSWORD=x",
                     "Claude-Gold-Bot/data/bot.sqlite": "leeg", "Claude-Gold-Bot/../buiten.txt": "x",
                     "Claude-Gold-Bot/config/settings.json": json.dumps(
                         {"risk": {"risk_per_trade_pct": 0.25}, "deelnemen": {"enabled": False}, "nieuw": {"a": 1},
                          "broker": {"terminal_path": "", "symbol": "XAUUSD"}, "mode": "AUTO_DEMO"}),
                     "Claude-Gold-Bot/Claude Gold Bot.exe": "nieuwe exe", "Claude-Gold-Bot/VERSION": "1.3.0"})
        U.apply_zip(z, self.root)
        self.assertEqual((self.root / "core" / "engine.py").read_text(), "nieuw")
        self.assertIn("mijngeheim", (self.root / "config" / "secrets.env").read_text())
        self.assertEqual((self.root / "data" / "bot.sqlite").read_text(), "db")
        self.assertFalse((self.root.parent / "buiten.txt").exists())
        cfg = json.loads((self.root / "config" / "settings.json").read_text())
        self.assertEqual(cfg["risk"]["risk_per_trade_pct"], 0.5)          # eigen keuze blijft
        self.assertTrue(cfg["deelnemen"]["enabled"])
        self.assertEqual(cfg["nieuw"], {"a": 1})                           # nieuwe sleutel komt erbij
        self.assertEqual(cfg["broker"]["terminal_path"], r"C:\MT5\terminal64.exe")
        self.assertEqual(cfg["broker"]["symbol"], "XAUUSD")
        self.assertEqual((self.root / "Claude Gold Bot.exe").read_bytes(), b"nieuwe exe")
        self.assertEqual((self.root / "VERSION").read_text(), "1.3.0")
        U.cleanup_old_exe(self.root)
        self.assertFalse((self.root / "Claude Gold Bot.exe.old").exists())

    def test_end_to_end_via_hub_with_sha_check(self):
        rel_dir = self.root / "hubdata" / "releases"
        rel_dir.mkdir(parents=True)
        zp = rel_dir / "Claude-Gold-Bot-1.3.0.zip"
        make_zip(zp, {"Claude-Gold-Bot/core/x.py": "x = 1", "Claude-Gold-Bot/VERSION": "1.3.0"})
        sha = hashlib.sha256(zp.read_bytes()).hexdigest()
        (self.root / "hubdata" / "hub_release.json").write_text(json.dumps(
            {"versie": "1.3.0", "bestand": zp.name, "sha256": sha, "notities": "test"}))
        hub = H.Hub(self.root / "hubdata" / "hub.sqlite")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H.make_handler(hub))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            cfg = json.loads((self.root / "config" / "settings.json").read_text())
            cfg["deelnemen"]["hub_url"] = f"http://127.0.0.1:{srv.server_address[1]}"
            (self.root / "config" / "settings.json").write_text(json.dumps(cfg))
            rel = U.check(self.root)
            self.assertTrue(rel["beschikbaar"])
            bad = dict(rel, sha256="0" * 64)
            self.assertIn("niets geïnstalleerd", U.download_and_install(self.root, bad))
            self.assertFalse((self.root / "core" / "x.py").exists())
            self.assertIn("1.3.0 geïnstalleerd", U.download_and_install(self.root, rel))
            self.assertEqual((self.root / "core" / "x.py").read_text(), "x = 1")
            self.assertFalse(U.check(self.root)["beschikbaar"])           # nu up-to-date
            with self.assertRaises(Exception):
                urllib.request.urlopen(cfg["deelnemen"]["hub_url"] + "/download/..%2Fhub.sqlite", timeout=5)
        finally:
            srv.shutdown()
            hub.conn.close()


class PackageTest(unittest.TestCase):
    def test_template_and_secret_scan(self):
        t = MP.template_settings({"risk": {"risk_per_trade_pct": 2.0}, "deelnemen": {"enabled": True},
                                  "hub": {"enabled": True, "deel_hub_url": "http://pc:8790"},
                                  "broker": {"terminal_path": "C:/x"}, "btc_signals": {"enabled": True}})
        self.assertEqual(t["risk"]["risk_per_trade_pct"], 0.25)
        self.assertEqual(t["deelnemen"], {"enabled": False, "hub_url": "http://pc:8790", "interval_minutes": 15})
        self.assertFalse(t["hub"]["enabled"] or t["btc_signals"]["enabled"])
        self.assertEqual(t["broker"]["terminal_path"], "")
        d = Path(tempfile.mkdtemp())
        (d / "ok.py").write_text("print('hallo')")
        self.assertEqual(MP.scan_for_secrets(d), [])
        (d / "lek.txt").write_text("TELEGRAM_TOKEN=1234567890:" + "A" * 35)
        (d / "config").mkdir()
        (d / "config" / "secrets.env").write_text("")
        self.assertEqual(sorted(MP.scan_for_secrets(d)), ["config/secrets.env", "lek.txt"])


if __name__ == "__main__":
    unittest.main()


class TemplateSafetyTest(unittest.TestCase):
    def test_participants_get_cautious_defaults_and_owner_hub(self):
        import json
        from tools.make_package import ROOT as R, template_settings
        t = template_settings(json.loads((R / "config" / "settings.json").read_text(encoding="utf-8")))
        self.assertFalse(t["risk"]["daglimiet_uit_op_demo"])
        self.assertEqual(t["risk"]["max_daily_loss_pct"], 1.0)
        self.assertEqual(t["deelnemen"]["hub_url"], "http://100.108.13.54:8790")
        self.assertFalse(t["deelnemen"]["enabled"])
        self.assertFalse(t["dashboard"]["remote"])
        self.assertEqual(t["hub"], {"enabled": False})

