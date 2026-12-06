import time
import unittest
from unittest import mock

from core import market
from tests.test_core import make_engine


class ShortGlitchTests(unittest.TestCase):
    def _engine(self, delay=30):
        e, br = make_engine("SIGNAL_ONLY")
        e.alert_delay = delay
        e.startup()
        e.step()
        self.assertEqual(e.status, market.OPEN)
        e.tg.sent.clear()
        return e, br

    def test_short_disconnect_only_logged(self):
        e, br = self._engine()
        br.connected, br.term_alive = False, True
        e.step()
        self.assertEqual(e.status, market.DISCONNECTED)
        br.connected = True
        e.step()
        self.assertEqual(e.status, market.OPEN)
        self.assertEqual([m for m in e.tg.sent if "DATAPROBLEEM" in m or "HERSTELD" in m], [])
        kinds = [r[0] for r in e.db.conn.execute("SELECT kind FROM events")]
        self.assertIn("KORTE_HAPERING", kinds)

    def test_long_disconnect_alerts_and_recovers(self):
        e, br = self._engine()
        br.connected, br.term_alive = False, True
        t0 = time.time()
        with mock.patch("core.engine.time.time", return_value=t0):
            e.step()
        self.assertFalse(any("DATAPROBLEEM" in m for m in e.tg.sent))
        with mock.patch("core.engine.time.time", return_value=t0 + 31):
            e.step()
        self.assertTrue(any("DATAPROBLEEM" in m for m in e.tg.sent))
        br.connected = True
        with mock.patch("core.engine.time.time", return_value=t0 + 40):
            e.step()
        self.assertTrue(any("VERBINDING HERSTELD" in m for m in e.tg.sent))
        self.assertTrue(any("DATA HERSTELD" in m for m in e.tg.sent))


class JournalTests(unittest.TestCase):
    def test_trade_note_and_list(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        self.assertIn("Gebruik", e.journal("/trade", "/trade"))
        self.assertIn("Genoteerd", e.journal("/trade", "/trade koop na dip, SL 30 TP 30"))
        out = e.journal("/dagboek", "/dagboek")
        self.assertIn("koop na dip", out)
        self.assertIn("bid 2000.00", out)

    def test_commands_via_queue(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        e.tg.commands.put("/trade test notitie")
        e.tg.commands.put("/dagboek")
        e._process_commands()
        self.assertTrue(any("Genoteerd" in m for m in e.tg.sent))
        self.assertTrue(any("test notitie" in m for m in e.tg.sent))


if __name__ == "__main__":
    unittest.main()
