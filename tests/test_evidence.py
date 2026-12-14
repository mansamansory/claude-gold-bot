import tempfile
import unittest
from pathlib import Path

from core import evidence
from data.db import Database


class EvidenceTest(unittest.TestCase):
    def test_report_from_live_like_data(self):
        db = Database(Path(tempfile.mkdtemp()) / "b.sqlite")
        c = db.conn
        db.order_intent("CGB-731d38d050", "SELL", 0.01, 3758.88, 3691.62)     # oude W3 (zonder poot in commentaar)
        db.order_update("CGB-731d38d050", "FILLED", 107079164, 3736.5)
        db.order_intent("CGB-T418376fa", "BUY", 0.01, 3671.51, 3677.51)       # testtrade fase 5: telt niet
        db.order_update("CGB-T418376fa", "FILLED", 103380148, 3674.38)
        for row in ((107079164, "SELL", 0.01, 3736.5, 3691.62, 44.88), (103380148, "BUY", 0.01, 3674.38, 3676.34, 1.96)):
            c.execute("INSERT INTO trades(ticket, side, volume, price_open, price_close, profit, commission, swap, close_utc,"
                      " close_reason) VALUES(?,?,?,?,?,?,0,0,'x','TP')", row)
        c.execute("CREATE TABLE manual_trades (ticket INTEGER PRIMARY KEY, side TEXT, volume REAL, entry REAL, sl REAL, "
                  "tp REAL, open_utc TEXT, seen_utc TEXT, comment TEXT, context TEXT, drawings TEXT, note TEXT, exit REAL, "
                  "profit REAL, close_utc TEXT, reason TEXT)")
        c.execute("INSERT INTO manual_trades(ticket, side, entry, sl, exit, close_utc) VALUES(1,'BUY',3686.32,3681.14,3691.44,'x')")
        c.commit()
        bt = evidence.bot_trades(c)
        self.assertEqual(list(bt), ["W3"])
        self.assertAlmostEqual(bt["W3"][0], 2.0, places=1)
        self.assertAlmostEqual(evidence.manual_trades(c)[0], 0.99, places=2)
        rep = evidence.report(c)
        self.assertIn("Bot W3: n 1 · gem +2.01R", rep)
        self.assertIn("te weinig trades", rep)
        self.assertIn("W3 1× +2.0R", evidence.summary_line(c))
        s = evidence.stats([0.1] * 10 + [-0.1] * 5)
        self.assertGreater(s["nodig"], 0)
        db.conn.close()


if __name__ == "__main__":
    unittest.main()


class AIShadowEvidenceTest(unittest.TestCase):
    def test_ai_shadow_and_calibration_in_report(self):
        import sqlite3
        from core import evidence
        from strategy.ai_learning import ensure_schema
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE ai_decisions (id INTEGER PRIMARY KEY, ts_utc TEXT, model TEXT, actie TEXT, prijs REAL, "
                  "sl_afstand REAL, tp_afstand REAL, vertrouwen REAL, reden TEXT, status TEXT, tokens_in INTEGER, tokens_out INTEGER)")
        ensure_schema(c)
        for i in range(12):
            c.execute("INSERT INTO ai_decisions(ts_utc, vertrouwen, voorstel, schaduw_r) VALUES('x', 0.9, 'SELL', -1.0)")
            c.execute("INSERT INTO ai_decisions(ts_utc, vertrouwen, voorstel, schaduw_r) VALUES('x', 0.3, 'BUY', 0.5)")
        txt = "\n".join(evidence.ai_shadow_lines(c))
        self.assertIn("n 24", txt)
        self.assertIn("GEEN beter resultaat", txt)
