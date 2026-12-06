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


if __name__ == "__main__":
    unittest.main()
