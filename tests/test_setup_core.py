import io
import json
import tempfile
import unittest
from pathlib import Path

from tools import setup_core as S

TOKEN = "1234567890:" + "A" * 35


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_for(updates):
    def op(url, data=None, timeout=20):
        if url.endswith("/getMe"):
            return FakeResp(json.dumps({"ok": True, "result": {"username": "mijn_goud_bot"}}).encode())
        if url.endswith("/getUpdates"):
            return FakeResp(json.dumps({"ok": True, "result": updates}).encode())
        if url.endswith("/sendMessage"):
            return FakeResp(b'{"ok": true}')
        raise AssertionError(url)
    return op


class SetupCoreTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "config").mkdir()
        (self.root / "config" / "settings.json").write_text(json.dumps(
            {"broker": {"terminal_path": ""}, "deelnemen": {"enabled": True, "hub_url": "http://127.0.0.1:8790"}}))

    def test_secrets_roundtrip_keeps_password(self):
        self.assertTrue(S.needs_setup(self.root))
        S.write_secrets({"MT5_LOGIN": "123", "MT5_PASSWORD": "geheim", "MT5_SERVER": "X-Demo",
                         "TELEGRAM_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": "55"}, self.root)
        self.assertFalse(S.needs_setup(self.root))
        S.write_secrets({"MT5_LOGIN": "456", "MT5_PASSWORD": ""}, self.root)      # leeg = houden
        s = S.read_secrets(self.root)
        self.assertEqual((s["MT5_LOGIN"], s["MT5_PASSWORD"], s["TELEGRAM_CHAT_ID"]), ("456", "geheim", "55"))

    def test_validate(self):
        self.assertEqual(S.validate({"MT5_LOGIN": "123", "TELEGRAM_TOKEN": TOKEN, "MT5_PATH": r"C:\x\terminal64.exe"}), [])
        self.assertEqual(len(S.validate({"MT5_LOGIN": "12a", "TELEGRAM_TOKEN": "fout", "MT5_PATH": "x.exe",
                                         "TELEGRAM_CHAT_ID": "abc"})), 4)

    def test_settings_update_share_off_for_new_user(self):
        S.update_settings(self.root, r"C:\MT5\terminal64.exe", False, "")
        cfg = json.loads((self.root / "config" / "settings.json").read_text())
        self.assertEqual(cfg["broker"]["terminal_path"], r"C:\MT5\terminal64.exe")
        self.assertFalse(cfg["deelnemen"]["enabled"])

    def test_telegram_find(self):
        upd = [{"message": {"chat": {"id": 777, "type": "private"}, "from": {"id": 888, "first_name": "Jan"}}}]
        r = S.telegram_find(TOKEN, opener=opener_for(upd))
        self.assertEqual((r["chat"], r["user"], r["naam"]), ("777", "888", "Jan"))
        self.assertTrue(S.telegram_test(TOKEN, "777", opener=opener_for(upd)))
        r = S.telegram_find(TOKEN, opener=opener_for([]))
        self.assertFalse(r["ok"])
        self.assertIn("@mijn_goud_bot", r["fout"])

    def test_check_mt5_without_venv(self):
        r = S.check_mt5("x", "1", "p", "s", root=self.root)
        self.assertFalse(r["ok"])
        self.assertIn("INSTALL.bat", r["fout"])

    def test_check_mt5_parses_result_and_never_passes_password_in_args(self):
        (self.root / ".venv" / "Scripts").mkdir(parents=True)
        (self.root / ".venv" / "Scripts" / "python.exe").write_text("")
        seen = {}

        class R:
            stdout = '{"ok": true, "demo": false, "server": "S", "broker": "B", "valuta": "EUR"}\n'

        def run(args, **kw):
            seen["args"], seen["input"] = args, kw["input"]
            return R()
        r = S.check_mt5("p", "1", "geheim", "s", root=self.root, run=run)
        self.assertTrue(r["ok"] and not r["demo"])
        self.assertNotIn("geheim", " ".join(seen["args"]))            # wachtwoord via stdin, niet in procesargumenten
        self.assertIn("geheim", seen["input"])


if __name__ == "__main__":
    unittest.main()
