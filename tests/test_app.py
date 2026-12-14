import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import app, launcher


class AppTest(unittest.TestCase):
    def test_api_status_has_version(self):
        s = app.Api().status()
        self.assertEqual(s["versie"], app.APP_VERSION)
        self.assertIn("bot", s)

    def test_notifier_only_new_events(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "data").mkdir()
        db = tmp / "data" / "bot.sqlite"
        c = sqlite3.connect(db)
        c.execute("CREATE TABLE orders(client_id, ts_utc, side, volume, sl, tp, status, ticket, price, retcode, detail)")
        c.execute("CREATE TABLE trades(ticket, side, volume, price_open, price_close, profit, commission, swap, close_utc, close_reason)")
        c.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, ts_utc, level, kind, message)")
        c.execute("INSERT INTO trades VALUES(1,'SELL',0.01,3736.5,3691.62,44.88,-0.08,0,'x','TP')")
        c.commit()
        got = []
        with mock.patch.object(launcher, "ROOT", tmp):
            n = app.Notifier(lambda t, m: got.append((t, m)))
            self.assertEqual(n.poll(), [])                        # bestaande trade bij opstarten niet melden
            c.execute("INSERT INTO trades VALUES(2,'BUY',0.08,3700,3720,160,-0.5,0,'y','TP')")
            c.execute("INSERT INTO events(ts_utc,level,kind,message) VALUES('t','INFO','REGIME_OMSLAG','H1 BEARISH → BULLISH')")
            c.commit()
            out = n.poll()
        self.assertEqual(len(out), 2)
        self.assertIn("+160.00", got[0][1])
        self.assertEqual(got[1][0], "Trendomslag")
        c.close()


if __name__ == "__main__":
    unittest.main()
