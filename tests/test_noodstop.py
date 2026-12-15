"""Noodstop (eigenaar 15-12-2026 'nood-stop op alle 5'): stop op posities zonder stop, alleen genoemde tickets."""
import json
import tempfile
import unittest
from pathlib import Path

from core.models import BUY, SELL, Position
from tests.test_core import make_engine


class NoodstopTest(unittest.TestCase):
    def test_sets_stop_only_on_listed_positions_without_stop(self):
        e, b = make_engine("AUTO_DEMO")
        self.assertTrue(e.startup())
        folder = Path(tempfile.mkdtemp())
        e.stop_file = folder / "STOP"
        b._pos[1] = Position(1, SELL, 0.12, 2000.0, 0.0, 1980.0, e.magic, "CGB-AI-x", -50.0)       # bot, geen stop
        b._pos[2] = Position(2, SELL, 0.10, 1999.0, 0.0, 1970.0, 0, "", -40.0)                     # handmatig, geen stop
        b._pos[3] = Position(3, SELL, 0.10, 1999.0, 2030.0, 1970.0, 0, "", -40.0)                  # handmatig, heeft stop
        b._pos[4] = Position(4, BUY, 0.10, 1999.0, 0.0, 2050.0, 0, "", 5.0)                        # niet genoemd
        (folder / "NOODSTOP").write_text(json.dumps({"tickets": [1, 2, 3, 99], "afstand_usd": 15}))
        e.step()
        ask = b.tick().ask
        self.assertAlmostEqual(b._pos[1].sl, round(ask + 15, 2))
        self.assertAlmostEqual(b._pos[2].sl, round(ask + 15, 2))
        self.assertEqual(b._pos[3].sl, 2030.0)                       # bestaande stop nooit verruimd/aangeraakt
        self.assertEqual(b._pos[4].sl, 0.0)                          # niet genoemd → niet aangeraakt
        self.assertEqual(len(b._pos), 4)                             # niets gesloten of geopend
        self.assertFalse((folder / "NOODSTOP").exists())             # eenmalig
        res = json.loads((folder / "NOODSTOP_KLAAR").read_text())
        self.assertEqual({r.get("ticket") for r in res}, {1, 2, 3, 99})
        self.assertTrue(any("NOODSTOP" in m for m in e.tg.sent))


if __name__ == "__main__":
    unittest.main()
