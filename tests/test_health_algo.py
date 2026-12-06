import unittest
from datetime import datetime, timezone

from core.timeutil import iso, utc_now
from tests.test_core import make_engine


class HealthAlgoTests(unittest.TestCase):
    def test_health_report(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        out = e.health(utc_now())
        self.assertIn("GEZONDHEID", out)
        self.assertIn("Draait sinds", out)
        self.assertIn("Algo Trading in MT5: onbekend", out)
        br.algo_allowed = False
        self.assertIn("Algo Trading in MT5: UIT", e.health(utc_now()))

    def test_button_refused_when_algo_off(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        br.algo_allowed = False
        p = {"created": iso(utc_now()), "action": "BUY", "reason": "t", "entry_ref": 2000.0, "sl": 1990.0,
             "tp": 2020.0, "price": 2000.2}
        ok, why = e._confirm_order(p)
        self.assertFalse(ok)
        self.assertIn("Algo Trading", why)


if __name__ == "__main__":
    unittest.main()
