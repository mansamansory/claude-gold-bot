"""Gedeelde SQLite-verbinding over threads (fout gezien op de pc 15-12 13:47Z: werkboekregels None)."""
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from data.db import Database


def hammer(conn_execute, n_threads=6, loops=400):
    errors = []

    def work():
        for _ in range(loops):
            row = conn_execute("SELECT versie, regels FROM wb WHERE status='actief' ORDER BY versie DESC LIMIT 1")
            r = row.fetchone() if hasattr(row, "fetchone") else row
            if r is None or r[1] is None:
                errors.append(r)
                continue
            json.loads(r[1])
    ts = [threading.Thread(target=work) for _ in range(n_threads)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return errors


class ThreadSafetyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _fill(self, ex, commit):
        ex("CREATE TABLE wb (versie INTEGER PRIMARY KEY, regels TEXT, status TEXT)")
        for v in range(1, 40):
            ex("INSERT INTO wb(regels, status) VALUES(?, ?)", (json.dumps(["regel"] * 5), "vorig"))
        ex("INSERT INTO wb(regels, status) VALUES(?, 'actief')", (json.dumps(["actief"] * 5),))
        commit()

    def test_safe_connection_never_returns_broken_rows(self):
        db = Database(Path(self.tmp.name) / "t.sqlite")
        self._fill(db.conn.execute, db.conn.commit)
        self.assertEqual(hammer(db.conn.execute), [])

    def test_result_behaves_like_cursor(self):
        db = Database(Path(self.tmp.name) / "t.sqlite")
        cur = db._x("INSERT INTO events(ts_utc, level, kind, message) VALUES('t','I','K','m')")
        self.assertEqual(cur.rowcount, 1)
        self.assertGreater(cur.lastrowid, 0)
        db._x("INSERT INTO events(ts_utc, level, kind, message) VALUES('t','I','K','m2')")
        r = db.conn.execute("SELECT message FROM events ORDER BY id")
        self.assertEqual(r.fetchone(), ("m",))
        self.assertEqual(r.fetchall(), [("m2",)])
        self.assertIsNone(r.fetchone())
        self.assertEqual([x[0] for x in db.conn.execute("SELECT message FROM events")], ["m", "m2"])
        self.assertEqual(db.conn.execute("SELECT 1").fetchmany(5), [(1,)])

    def test_backup_still_works(self):
        db = Database(Path(self.tmp.name) / "t.sqlite")
        db.set("x", 1)
        db.backup(Path(self.tmp.name) / "b" / "kopie.sqlite")
        c = sqlite3.connect(Path(self.tmp.name) / "b" / "kopie.sqlite")
        self.assertEqual(c.execute("SELECT COUNT(*) FROM state").fetchone()[0], 1)
        c.close()


if __name__ == "__main__":
    unittest.main()
