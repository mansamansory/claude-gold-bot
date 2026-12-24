import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from research import spiegeltest_qwen as s

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "bot.sqlite"
CFG = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))["ai_trader"]


def model(f):
    def post(body):
        k, v = f(json.loads(body["messages"][0]["content"]))
        return {"content": [{"type": "text", "text": json.dumps({"actie": "NIETS", "voorkeur": "SELL", "koop_score": k,
                "verkoop_score": v, "stop": "middel", "doel_x": 2, "reden": ""})}], "usage": {}}
    return post


def kijkt(sn):
    x = max(-.4, min(.4, sn["actuele_trend"]["horizon"]["4u"]["pct"] + .001))
    return .5 + x, .5 - x


def geheugen(sn):
    k, v = kijkt(sn)
    return k - (.3 if sn["jouw_laatste_instappen"] else 0), v


@unittest.skipUnless(DB.exists() and (ROOT / "research" / "data" / "spiegel_momenten.json.gz").exists(),
                     "heeft de pc-database en spiegel_momenten nodig (staan niet in Git)")
class T(unittest.TestCase):
    def draai(self, f, n=60):
        with tempfile.TemporaryDirectory() as t:
            return s.draai(s.lees_momenten()[:n], CFG, DB, 1, Path(t) / "u.jsonl", model(f))

    def test_model_dat_kijkt(self):
        r = self.draai(kijkt)
        self.assertEqual([r[g]["oordeel"] for g in ("huidig", "leeg")], ["KIJKT NAAR DE MARKT"] * 2, r)

    def test_model_dat_altijd_verkoopt(self):
        r = self.draai(lambda sn: (.3, .65))
        self.assertEqual(r["huidig"]["oordeel"], "KIEST VASTE KANT"); self.assertFalse(r["geheugen_oorzaak"])

    def test_geheugen_als_oorzaak(self):
        r = self.draai(geheugen)
        self.assertTrue(r["geheugen_oorzaak"], r); self.assertEqual(r["leeg"]["oordeel"], "KIJKT NAAR DE MARKT")

    def test_spiegel_wisselt_kansen_en_trend(self):
        db, fout = s.KopieDB(DB, True), 0
        w = {"OP": "NEER", "NEER": "OP"}
        for m in s.lees_momenten():
            a, b = s.marktbeeld(m, db, False), s.marktbeeld(m, db, True)
            fout += len(a["kansen"]["koop"]) != len(b["kansen"]["verkoop"]) or len(a["kansen"]["verkoop"]) != len(b["kansen"]["koop"])
            fout += w.get(a["actuele_trend"]["kort"], a["actuele_trend"]["kort"]) != b["actuele_trend"]["kort"]
            self.assertAlmostEqual(a["prijs"]["mid"], b["prijs"]["mid"], 2)
            self.assertLessEqual(max(c[0] for c in m["h1"]) + 3600, m["nu"])
        print("spiegelafwijkingen", fout, "van 120"); self.assertLessEqual(fout, 3)

    def test_slot_en_hervatten(self):
        c = s.KopieDB(DB).conn
        with tempfile.TemporaryDirectory() as t:
            e = Path(t) / "e.json"
            for k in s.KANDIDATEN:
                c.execute("UPDATE arena_spelers SET status='kandidaat' WHERE id=?", (k,))
            self.assertEqual(len(s.poort(c, e)), 4)
            e.write_text('{"klaar": true}'); self.assertEqual(len(s.poort(c, e)), 3)
            c.execute("UPDATE arena_spelers SET status='afgevallen' WHERE id IN (21,30,43)")
            self.assertEqual(s.poort(c, e), [])
            n = [0]
            def tel(sn): n[0] += 1; return .4, .6
            u = Path(t) / "u.jsonl"; mm = s.lees_momenten()[:2]
            s.draai(mm, CFG, DB, 1, u, model(tel)); s.draai(mm, CFG, DB, 1, u, model(tel))
            self.assertEqual(n[0], 8)

    def test_database_onaangeroerd(self):
        k = s.KopieDB(DB, True)
        self.assertEqual(k.conn.execute("SELECT COUNT(*) FROM ai_decisions").fetchone()[0], 0)
        self.assertGreater(sqlite3.connect(DB).execute("SELECT COUNT(*) FROM ai_decisions").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
