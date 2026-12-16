"""Eigenaar 16-12-2026: historische toets vóór elke AI-instap (regel R8, research/prereg_ronde24_situatiefilter.md)."""
import unittest

from strategy.situatiefilter import kans_type, lookup, situation, verdict

K = {"koop": ["m15: sweep onder de bodem, terug gesloten", "h1: hogere toppen en bodems"],
     "verkoop": ["12 uur +0.8% (mogelijk overstrekt)"]}
TABLE = {"situaties": {"BUY|structuur_h1+sweep_m15": {"n": 350, "gem_r": 0.06, "t": 1.4},
                       "SELL|beweging_overstrekt": {"n": 900, "gem_r": -0.09, "t": -3.1},
                       "BUY|geen": {"n": 120, "gem_r": 0.2, "t": 2.5}}}


class SituatieTest(unittest.TestCase):
    def test_types_match_bot_texts(self):
        self.assertEqual(kans_type("m15: sweep onder de bodem, terug gesloten"), "sweep_m15")
        self.assertEqual(kans_type("h1: choch op (breuk omhoog)"), "breuk_h1")
        self.assertEqual(kans_type("m15: daling verliest kracht"), "verzwakking_m15")
        self.assertEqual(kans_type("bij de laag van vorige dag (3650.1)"), "niveau_vorige_dag")
        self.assertEqual(kans_type("bij de top van vandaag (3700)"), "niveau_vandaag")
        self.assertEqual(kans_type("12 uur -0.7% (momentum omlaag)"), "beweging_mee")
        self.assertEqual(kans_type("12 uur +0.8% (mogelijk overstrekt)"), "beweging_overstrekt")

    def test_situation_key(self):
        self.assertEqual(situation("BUY", K), "BUY|structuur_h1+sweep_m15")
        self.assertEqual(situation("BUY", {"koop": []}), "BUY|geen")

    def test_f1_needs_evidence(self):
        self.assertTrue(verdict("BUY", K, "F1", TABLE)[0])
        self.assertFalse(verdict("SELL", K, "F1", TABLE)[0])
        self.assertFalse(verdict("BUY", {"koop": []}, "F1", TABLE)[0])          # n < 200 → geen bewijs
        self.assertFalse(verdict("BUY", {"koop": ["h1: lagere toppen"]}, "F1", TABLE)[0])   # onbekend → nee

    def test_f2_vetoes_clear_losers_only(self):
        self.assertFalse(verdict("SELL", K, "F2", TABLE)[0])
        self.assertTrue(verdict("BUY", {"koop": []}, "F2", TABLE)[0])
        self.assertTrue(verdict("BUY", {"koop": ["h1: lagere toppen"]}, "F2", TABLE)[0])

    def test_informative_never_blocks(self):
        ok, info = verdict("SELL", K, "informatief", TABLE)
        self.assertTrue(ok)
        self.assertEqual(info["n"], 900)
        self.assertEqual(lookup("SELL", K, TABLE)["gem_r"], -0.09)


class RulebookR8Test(unittest.TestCase):
    def test_r8_blocks_in_f2(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from data.db import Database
        from strategy.ai_learning import ensure_schema
        from strategy.ai_trader import AITrader
        from tests.test_ai_learning import T0
        from tests.test_core import FakeTG
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Database(Path(tmp.name) / "t.sqlite")
        ai = AITrader({"enabled": True, "provider": "anthropic", "regels": {"historisch_filter": "F2"}}, db, FakeTG(),
                      "sk", post=lambda b: {})
        ensure_schema(db.conn)
        p = {"actie": "SELL", "koop_score": 0.2, "verkoop_score": 0.8, "kansen_n": {"SELL": 1}, "spread": 0.2,
             "kansen": K}
        with mock.patch("strategy.situatiefilter.load", return_value=TABLE):
            self.assertTrue(ai.rulebook(p, [], T0).startswith("R8"))
            p2 = dict(p, actie="BUY", koop_score=0.8, verkoop_score=0.2, kansen_n={"BUY": 2})
            self.assertIsNone(ai.rulebook(p2, [], T0))
            self.assertEqual(p2["historisch"]["n"], 350)


if __name__ == "__main__":
    unittest.main()
