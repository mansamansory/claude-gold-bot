import unittest

from tools.watchdog import MAX_RESTARTS, decide


class WatchdogTests(unittest.TestCase):
    def test_running_ok_and_hang(self):
        self.assertEqual(decide(True, "START", 5, {}, 1e6)[0], "ok")
        self.assertEqual(decide(True, "START", 120, {}, 1e6)[0], "hang_alert")
        self.assertEqual(decide(True, "START", 120, {"last_hang_alert": 1e6 - 60}, 1e6)[0], "ok")   # niet spammen

    def test_deliberate_stop_is_respected(self):
        self.assertEqual(decide(False, "STOP", 500, {}, 1e6)[0], "stopped")

    def test_restart_and_limit(self):
        self.assertEqual(decide(False, "START", 30, {}, 1e6)[0], "restart")
        st = {"restarts": [1e6 - 100 * k for k in range(MAX_RESTARTS)]}
        self.assertEqual(decide(False, "START", 30, st, 1e6)[0], "limit_alert")
        st["last_limit_alert"] = 1e6 - 10
        self.assertEqual(decide(False, "START", 30, st, 1e6)[0], "ok")
        old = {"restarts": [1e6 - 7 * 3600] * 5}       # buiten het 6-uursvenster
        self.assertEqual(decide(False, "START", 30, old, 1e6)[0], "restart")


class TelegramStartTests(unittest.TestCase):
    def test_only_owner_botaan_starts(self):
        from tools.watchdog import wants_start
        msg = lambda uid, chat, text, upd: {"update_id": upd, "message": {"chat": {"id": chat}, "from": {"id": uid}, "text": text}}
        self.assertEqual(wants_start([msg(7, 5, "/botaan", 10)], "5", "7"), (True, 10, False))
        self.assertEqual(wants_start([msg(9, 5, "/botaan", 11)], "5", "7"), (False, 11, False))   # vreemde gebruiker
        self.assertEqual(wants_start([msg(7, 5, "/status", 12)], "5", "7"), (False, 12, True))
        self.assertEqual(wants_start([], "5", "7"), (False, None, False))

    def test_start_guard_prevents_double_start(self):
        st = {"starting_until": 1e6 + 100}
        self.assertEqual(decide(False, "START", 30, st, 1e6)[0], "starting")
        self.assertEqual(decide(False, "STOP", 30, st, 1e6)[0], "starting")
        self.assertEqual(decide(False, "START", 30, st, 1e6 + 200)[0], "restart")


if __name__ == "__main__":
    unittest.main()


class LockTests(unittest.TestCase):
    def test_second_lock_refused_even_if_file_has_content(self):
        import tempfile
        from pathlib import Path
        from core.lock import SingleInstance
        p = Path(tempfile.mkdtemp()) / "bot.lock"
        p.write_text("1234")                         # oud pid van een vorige run
        a, b = SingleInstance(p), SingleInstance(p)
        self.assertTrue(a.acquire())
        self.assertFalse(b.acquire())
        a.release()
        self.assertTrue(b.acquire())
        b.release()


class PowerTests(unittest.TestCase):
    def test_power_never_runs_once(self):
        import tools.watchdog as W
        calls = []

        class R:
            returncode, stderr, stdout = 0, "", ""
        flag = W.ROOT / "data" / "POWER_NOOIT"
        flag.parent.mkdir(exist_ok=True)
        flag.write_text("")
        sent = []
        orig_tg, orig_log = W.telegram, W.log
        W.telegram, W.log = sent.append, lambda m: None
        try:
            msg = W.power_never(run=lambda c, **k: calls.append(c) or R())
            self.assertEqual(len(calls), 4)
            self.assertIn("standby-timeout-ac 0: OK", msg)
            self.assertFalse(flag.exists())
            self.assertEqual(W.power_never(run=lambda c, **k: calls.append(c) or R()), "")   # tweede keer niets
        finally:
            W.telegram, W.log = orig_tg, orig_log
            if flag.exists():
                flag.unlink()


class HerstartFlagTest(unittest.TestCase):
    def test_flag_once(self):
        from tools import watchdog as w
        flag = w.ROOT / "data" / "HERSTART"
        existed = flag.exists()
        flag.parent.mkdir(exist_ok=True)
        flag.touch()
        try:
            self.assertTrue(w.herstart_flag())
            self.assertFalse(w.herstart_flag())
        finally:
            if existed:
                flag.touch()


class LauncherAndBuildTest(unittest.TestCase):
    def test_launcher_status_and_build_flag(self):
        from unittest import mock
        from tools import launcher, watchdog as w
        s = launcher.status()
        self.assertIn("bot", s)
        self.assertIsInstance(launcher.port(), int)
        self.assertIn("Nog geen", launcher.log_tail()) if not (launcher.ROOT / "logs" / "bot.log").exists() else None
        done = w.ROOT / "data" / "BUILD_KLAAR"
        existed = done.exists()
        done.write_text("OK", encoding="utf-8")
        try:
            with mock.patch.object(w, "telegram") as tg, mock.patch.object(w, "log"):
                self.assertIn("gebouwd", w.build_exe())
                tg.assert_called_once()
            self.assertFalse(done.exists())
            self.assertEqual(w.build_exe(), "")            # geen vlag: niets doen
        finally:
            if existed:
                done.write_text("OK", encoding="utf-8")
