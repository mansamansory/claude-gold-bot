"""Regel eigenaar 23-12-2026: verlies-stop geraakt → alle botposities in de winst direct sluiten."""
import json
import unittest
from pathlib import Path
from unittest import mock

from core.models import BUY, SELL, OrderResult, Position


def pos(t, side=SELL, profit=20.0, magic=None, leg="AI", sl=2050.0):
    return Position(t, side, 0.02, 2010.0 if side == SELL else 1990.0, sl, 1950.0, magic, f"CGB-{leg}-{t}", profit)


class SluitWinstNaStopTest(unittest.TestCase):
    def setup(self, **cfg):
        import tests.test_multi_leg as T
        from strategy.regime_r import RegimeR
        c = json.loads(json.dumps(T.CFG))
        c["sluit_winst_na_stop"] = {"enabled": True, "richting": "alle", **cfg}
        with mock.patch.object(T, "CFG", c):
            e, b = T.EngineMultiLegTest.make(None)
        p = mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (False, "test")))
        p.start()
        self.addCleanup(p.stop)
        self.assertTrue(e.startup())
        e.step()                          # eerste ronde: candle verwerkt, daarna alleen de 2-seconden-lus
        for x in (pos(1, profit=-36, magic=e.magic), pos(2, magic=e.magic), pos(3, BUY, 8, e.magic, "G1", 1950.0),
                  pos(4, profit=-5, magic=e.magic), pos(5, magic=999)):
            b._pos[x.ticket] = x
        e.known_tickets = {1, 2, 3, 4}
        return e, b

    def test_verlies_stop_sluit_alle_winst_in_dezelfde_ronde(self):
        e, b = self.setup()
        b.sim_close(1, 2028.0, "SL")
        e.step()
        self.assertEqual(sorted(b._pos), [4, 5])          # verliezer en handmatige trade blijven
        self.assertEqual(sum("winstpositie(s) gesloten" in m for m in e.tg.sent), 1)
        e.step()                                           # eigen sluitingen (BOT) lokken niets nieuws uit
        self.assertEqual(sorted(b._pos), [4, 5])
        self.assertEqual(e.db.conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0], 3)

    def test_winst_stop_en_andere_sluiting_doen_niets(self):
        for prijs, reden in ((2000.0, "SL"), (2028.0, "BOT"), (2028.0, "HANDMATIG")):
            e, b = self.setup()
            b.sim_close(1, prijs, reden)
            e.step()
            self.assertEqual(sorted(b._pos), [2, 3, 4, 5], reden)

    def test_uit_en_zelfde_richting(self):
        for cfg, over in (({"enabled": False}, [2, 3, 4, 5]), ({"richting": "zelfde"}, [3, 4, 5])):
            e, b = self.setup(**cfg)
            b.sim_close(1, 2028.0, "SL")
            e.step()
            self.assertEqual(sorted(b._pos), over)

    def test_signal_only_sluit_niets(self):
        e, b = self.setup()
        e.db.set("mode_override", "SIGNAL_ONLY")
        b.sim_close(1, 2028.0, "SL")
        e.step()
        self.assertEqual(sorted(b._pos), [2, 3, 4, 5])

    def test_late_dealinfo_wordt_herhaald(self):
        e, b = self.setup()
        b.sim_close(1, 2028.0, "SL")
        deal = b._closed.pop(1)
        e.step()
        self.assertEqual(sorted(b._pos), [2, 3, 4, 5])
        b._closed[1] = deal
        e.step()
        self.assertEqual(sorted(b._pos), [4, 5])

    def test_mislukt_sluiten_opnieuw_en_daarna_alarm(self):
        e, b = self.setup()
        echt = b.close_position
        b.close_position = lambda p, c: OrderResult(False, "REJECTED", p.ticket, message="requote")
        b.sim_close(1, 2028.0, "SL")
        e.step()
        self.assertEqual(sorted(b._pos), [2, 3, 4, 5])
        b.close_position = echt
        e.step()
        self.assertEqual(sorted(b._pos), [4, 5])
        e, b = self.setup()
        e.SVS_POGING_S = -1
        b.close_position = lambda p, c: OrderResult(False, "REJECTED", p.ticket, message="requote")
        b.sim_close(1, 2028.0, "SL")
        e.step()
        e.step()
        self.assertEqual(sum("SLUITEN NA VERLIES-STOP MISLUKT" in m for m in e.tg.sent), 1)

    def test_live_instelling(self):
        d = json.loads((Path(__file__).resolve().parents[1] / "config" / "settings.json").read_text(encoding="utf-8"))
        self.assertTrue(d["sluit_winst_na_stop"]["enabled"])
        self.assertEqual(d["sluit_winst_na_stop"]["richting"], "alle")


if __name__ == "__main__":
    unittest.main()
