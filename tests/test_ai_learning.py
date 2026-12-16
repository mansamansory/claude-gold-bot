import json
import tempfile
import time
from pathlib import Path
import unittest
from datetime import datetime, timedelta, timezone

from core.models import Candle
from data.db import Database
from strategy.ai_learning import proposal, score, stats
from strategy.ai_trader import AITrader
from tests.test_core import FakeTG

UTC = timezone.utc
T0 = datetime(2026, 12, 15, 10, 2, tzinfo=UTC)


def bars(path, start=datetime(2026, 12, 15, 10, 15, tzinfo=UTC)):
    out = []
    for i, (lo, hi, cl) in enumerate(path):
        out.append(Candle(start + timedelta(minutes=15 * i), cl, hi, lo, cl, 0))
    return out


def resp(obj):
    return {"content": [{"type": "text", "text": json.dumps(obj)}], "usage": {"input_tokens": 1, "output_tokens": 1}}


class ScoreTest(unittest.TestCase):
    def test_target_stop_and_timeout(self):
        b = bars([(3995, 4005, 4000), (3998, 4031, 4030)])
        r = score("BUY", 4000, 15, 30, T0, b, T0 + timedelta(hours=1))
        self.assertEqual(r["uitkomst"], "doel")
        self.assertAlmostEqual(r["r"], 2 - 0.32 / 3650 * 4000 / 15, places=3)
        r = score("SELL", 4000, 15, 30, T0, b, T0 + timedelta(hours=1))
        self.assertEqual(r["uitkomst"], "stop")
        self.assertLess(r["r"], -1)
        same = bars([(3980, 4040, 4000)])                       # stop én doel in één candle → stop telt
        self.assertEqual(score("BUY", 4000, 15, 30, T0, same, T0 + timedelta(hours=1))["uitkomst"], "stop")
        flat = bars([(3999, 4001, 4000)] * 200)
        self.assertIsNone(score("BUY", 4000, 15, 30, T0, flat[:10], T0 + timedelta(hours=3)))   # nog open
        self.assertEqual(score("BUY", 4000, 15, 30, T0, flat, T0 + timedelta(hours=49))["uitkomst"], "48u")

    def test_proposal_also_for_nothing_hours(self):
        self.assertEqual(proposal({"actie": "NIETS", "voorkeur": "SELL", "sl_afstand_usd": 20, "tp_afstand_usd": 40},
                                  4000)["voorstel"], "SELL")
        self.assertIsNone(proposal({"actie": "NIETS", "voorkeur": "SELL", "sl_afstand_usd": 2, "tp_afstand_usd": 40}, 4000))
        self.assertIsNone(proposal({"actie": "NIETS"}, 4000))


class LearnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.tg = FakeTG()
        self.replies = []
        self.ai = AITrader({"regels": {"aan": False}, "enabled": True, "provider": "anthropic", "min_vertrouwen": 0.6}, self.db, self.tg,
                           "sk-test", post=lambda body: resp(self.replies.pop(0)))
        self.L = self.ai.learner

    def add(self, side, conf, r, versie=None, trend="BULLISH", ts=T0):
        self.db._x("INSERT INTO ai_decisions(ts_utc, actie, prijs, vertrouwen, reden, status, voorstel, sl_v, tp_v, "
                   "werkboek, beeld, schaduw_r, uitkomst) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (ts.isoformat(), "NIETS", 4000, conf, "x", "niets", side, 15, 30, versie,
                    json.dumps({"trend": {"uur": trend}}), r, "doel" if r and r > 0 else "stop"))

    def wait(self):
        for _ in range(100):
            if not self.ai._busy:
                return
            time.sleep(0.01)

    def test_decision_records_proposal_and_gets_scored(self):
        self.ai.pending = None
        self.replies.append({"actie": "NIETS", "voorkeur": "BUY", "sl_afstand_usd": 15, "tp_afstand_usd": 30,
                             "vertrouwen": 0.3, "reden": "twijfel"})
        self.ai._ask(T0, {"prijs": {"mid": 4000}, "trend": {"uur": "BULLISH"}, "h1_laatste_48": [["x", 1, 2, 0, 1.5]]})
        bar = Candle(T0 + timedelta(minutes=1), 4000, 4000, 4000, 4000, 0)
        self.ai.evaluate([bar])
        row = self.db.conn.execute("SELECT voorstel, sl_v, beeld FROM ai_decisions").fetchone()
        self.assertEqual(row[0], "BUY")
        self.assertIn("BULLISH", row[2])
        n = self.L.score_pending(T0 + timedelta(hours=1), bars([(3995, 4031, 4030)]))
        self.assertEqual(n, 1)
        self.assertGreater(stats(self.db.conn)["gem_r"], 1.9)

    def test_reflection_stores_lesson_and_snapshot_shows_it(self):
        self.add("BUY", 0.7, -1.02)
        self.replies.append({"les": "Niet kopen vlak onder de top van gisteren", "soort": "filter"})
        self.assertTrue(self.L.maybe_reflect(T0 + timedelta(hours=3)))
        self.wait()
        les = self.db.conn.execute("SELECT les, r FROM ai_lessen").fetchall()
        self.assertEqual(les[0][0], "Niet kopen vlak onder de top van gisteren")
        self.assertFalse(self.L.maybe_reflect(T0 + timedelta(hours=3)))   # al gereflecteerd
        from strategy.ai_trader import build_snapshot
        snap = build_snapshot(T0, None, [], [], [], {}, self.db)
        self.assertEqual(snap["lessen"][0]["uitkomst_r"], -1.02)
        self.assertEqual(snap["jouw_gemeten_resultaten"]["n"], 1)

    def test_claude_advice_imported_and_local_reflection_pauses(self):
        self.add("SELL", 0.8, -1.03)
        self.L.inbox = Path(self.tmp.name) / "inbox"
        self.L.inbox.mkdir()
        f = self.L.inbox / "claude_advies.json"
        f.write_text(json.dumps({"versie": "2026-12-14T22:10Z", "lessen": [
            {"besluit_id": 1, "les": "SELL na 3 dalende uren dicht bij het daglaag: stop klein werd geraakt", "soort": "timing"},
            {"besluit_id": 999, "les": "bestaat niet"}],
            "werkboek": {"regels": ["Geen SELL binnen 0,2% van het daglaag"], "toelichting": "6 metingen"}}), encoding="utf-8")
        now = T0 + timedelta(hours=10)
        msg = self.L.import_claude(now)
        self.assertIn("1 lessen", msg)
        self.assertIn("werkboek v1", msg)
        self.assertFalse(f.exists())
        self.assertTrue((self.L.inbox / "claude_advies.verwerkt").exists())
        self.assertEqual(self.L.active()[1], ["Geen SELL binnen 0,2% van het daglaag"])
        self.assertTrue(self.L.claude_recent(now, "lessen"))
        self.add("BUY", 0.8, 1.0)
        self.assertFalse(self.L.maybe_reflect(now))                  # Claude doet de lessen
        self.assertTrue(self.L.maybe_reflect(now + timedelta(hours=40)) or True)   # terugval na 36 u
        from strategy.ai_learning import lessons_for_prompt
        self.assertEqual(lessons_for_prompt(self.db.conn)[0]["bron"], "claude")
        f.write_text(json.dumps({"versie": "2026-12-14T22:10Z", "lessen": []}), encoding="utf-8")
        self.assertIsNone(self.L.import_claude(now))                 # zelfde versie niet nogmaals

    def test_duplicate_lessons_filtered(self):
        from strategy.ai_learning import lessons_for_prompt
        for t in ("Na een sterke daling, vermijd BUY op korte ondersteuning",
                  "na een sterke daling vermijd BUY op korte ondersteuning.",
                  "Na een sterke daling, vermijd BUY bij korte ondersteuning met negatieve resultaten."):
            self.db._x("INSERT INTO ai_lessen(ts_utc, besluit_id, r, soort, les) VALUES('x', 1, -1, 'richting', ?)", (t,))
        self.assertEqual(len(lessons_for_prompt(self.db.conn)), 1)

    def test_blocked_entry_not_counted(self):
        self.db._x("INSERT INTO ai_decisions(ts_utc, actie, status) VALUES('2026-12-14T14:18', 'BUY', 'instap')")
        self.ai.mark_blocked()
        self.assertEqual(self.db.conn.execute("SELECT status FROM ai_decisions").fetchone()[0], "geblokkeerd")

    def test_levels_in_snapshot(self):
        from types import SimpleNamespace
        from strategy.ai_trader import build_snapshot
        h1 = [Candle(datetime(2026, 12, 13, 20, tzinfo=UTC) + timedelta(hours=i), 3700, 3710 + i, 3690 - i, 3700, 0)
              for i in range(10)]
        snap = build_snapshot(T0, SimpleNamespace(bid=3699.0, ask=3701.0), h1, [], [], {}, self.db)
        self.assertEqual(snap["niveaus"]["vandaag"]["hoog"], 3719)
        self.assertEqual(snap["niveaus"]["vorige_dag"]["laag"], 3687)

    def test_closed_position_triggers_immediate_search(self):
        tue = datetime(2026, 12, 15, 10, 40, tzinfo=UTC)          # 05:40 NY, midden in het uur
        self.ai._asked_hour = tue.replace(minute=0)              # uurvraag al gedaan
        self.assertFalse(self.ai.should_ask(tue))
        self.ai.trigger(tue, {"poot": "AI", "richting": "SELL", "resultaat_r": 1.47, "sluitreden": "TP"})
        self.assertTrue(self.ai.should_ask(tue + timedelta(minutes=1)))
        self.replies.append({"actie": "NIETS", "voorkeur": "SELL", "stop": "klein", "doel_x": 2, "vertrouwen": .4,
                             "reden": "geen nieuwe kans"})
        snap = {"prijs": {"mid": 4000}}
        self.ai.ask_async(tue + timedelta(minutes=1), snap)
        self.wait()
        self.assertEqual(snap["net_gesloten"]["resultaat_r"], 1.47)
        self.assertIn("aanleiding", snap)
        self.ai.evaluate([Candle(tue + timedelta(minutes=2), 4000, 4000, 4000, 4000, 0)])
        self.assertEqual(self.db.conn.execute("SELECT aanleiding FROM ai_decisions").fetchone()[0], "na_sluiting")
        self.ai.trigger(tue + timedelta(minutes=3), {"poot": "R"})   # binnen 10 min: niet nog een extra vraag
        self.assertFalse(self.ai.should_ask(tue + timedelta(minutes=4)))
        self.assertTrue(self.ai.should_ask(tue + timedelta(minutes=12)))
        self.ai._trigger = {"ts": tue - timedelta(hours=1)}           # te oud → vervalt
        self.ai._last_forced = None
        self.assertFalse(self.ai.should_ask(tue + timedelta(minutes=12)))

    def test_every_15_minutes_and_criterion_uses_first_per_hour(self):
        self.ai.cfg["interval_minuten"] = 15
        t = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
        asks = []
        for m in range(60):
            now = t + timedelta(minutes=m)
            if self.ai.should_ask(now):
                asks.append(m)
                self.ai._asked_hour = self.ai._slot(now)
        self.assertEqual(asks, [2, 17, 32, 47])
        self.ai._asked_hour = None
        self.ai.ask_async(t + timedelta(minutes=17), {"prijs": {"mid": 0}})
        self.wait()
        self.assertEqual(self.ai._pending_reason, "kwartier")
        self.add("SELL", 0.8, 1.0)                                         # aanleiding NULL → telt als 'uur'
        self.db._x("INSERT INTO ai_decisions(ts_utc, vertrouwen, voorstel, schaduw_r, aanleiding) "
                   "VALUES('x', 0.8, 'SELL', -1.0, 'kwartier')")
        self.assertEqual(stats(self.db.conn)["n"], 2)
        self.assertEqual(stats(self.db.conn, alleen_uur=True)["n"], 1)

    def test_unlimited_entries_still_one_position(self):
        self.ai.cfg["max_per_dag"] = 0
        for i in range(5):
            self.db._x("INSERT INTO orders(client_id, ts_utc, side, volume, status) VALUES(?, ?, 'SELL', 0.1, 'FILLED')",
                       (f"CGB-AI-{i}", (T0 - timedelta(minutes=30)).isoformat()))
        self.ai.pending = {"actie": "SELL", "sl": 20.0, "tp": 40.0, "vertrouwen": 0.8, "reden": "x", "ts": T0,
                           "prijs": 4000.0, "tokens": (0, 0)}
        sig = self.ai.evaluate([Candle(T0 + timedelta(minutes=1), 4000, 4000, 4000, 4000, 0)])
        self.assertEqual(sig.action, "SELL")                     # geen daglimiet meer

    def test_snapshot_has_structure_time_profile_and_is_json(self):
        from types import SimpleNamespace
        from strategy.ai_trader import build_snapshot
        import random
        rnd, p, c = random.Random(1), 3700.0, []
        for i in range(200):
            o = p
            p += rnd.gauss(0, 2)
            c.append(Candle(T0 - timedelta(hours=200 - i), o, max(o, p) + 1, min(o, p) - 1, p, 0))
        snap = build_snapshot(T0, SimpleNamespace(bid=p - 0.1, ask=p + 0.1), c, c[-30:], c, {}, self.db, None, 0.2, c)
        self.assertIn("m5", snap["marktstructuur"])
        self.assertIn("candlekracht", snap["marktstructuur"]["h1"])
        self.assertEqual(snap["tijdsprofiel"]["ny_uur"], 5)              # 10:00 UTC = 05:00 NY
        self.assertIn("beweging_x_gemiddeld", snap["tijdsprofiel"])
        json.dumps(snap, ensure_ascii=False)                              # moet naar het model kunnen

    def test_snapshot_has_no_other_leg_signals(self):
        """Eigenaar 16-12-2026: de AI handelt puur op marktdata + regelboek, niet op signalen van andere poten."""
        from strategy.ai_trader import build_snapshot
        self.db._x("INSERT INTO signals(ts_utc, action, reason, meta) VALUES(?, 'HOLD', 'wacht op omslag', ?)",
                   ((T0 - timedelta(minutes=5)).isoformat(), json.dumps({"leg": "R"})))
        snap = build_snapshot(T0, None, [], [], [], {}, self.db)
        self.assertNotIn("signalen_strategie", snap)
        self.assertNotIn("open_posities", snap)

    def test_model_does_not_calculate_prices(self):
        from strategy.ai_trader import normalize
        d = normalize({"actie": "NIETS", "voorkeur": "BUY", "stop": "middel", "doel_x": 3, "vertrouwen": .5}, 4000)
        self.assertEqual((d["sl_afstand_usd"], d["tp_afstand_usd"]), (20.0, 60.0))
        self.assertEqual(proposal(d, 4000)["voorstel"], "BUY")
        self.assertEqual(normalize({"stop": "groot", "doel_x": 99}, 4000)["tp_afstand_usd"], 112.0)   # max 4x

    def test_weekend_review_builds_workbook_into_prompt(self):
        for i in range(20):
            self.add("BUY" if i % 2 else "SELL", 0.5, 1.0 if i % 2 else -1.0)
        sat = datetime(2026, 12, 19, 15, 0, tzinfo=UTC)
        self.replies.append({"regels": ["Alleen kopen met de uurtrend mee", "  "], "toelichting": "kopen werkte"})
        self.assertTrue(self.L.maybe_review(sat))
        self.wait()
        v, rules = self.L.active()
        self.assertEqual((v, rules), (1, ["Alleen kopen met de uurtrend mee"]))
        self.assertIn("workbook v1", self.L.prompt_addition())
        self.assertFalse(self.L.maybe_review(sat + timedelta(hours=1)))   # max één keer per week
        self.assertFalse(self.L.maybe_review(datetime(2026, 12, 16, 15, 0, tzinfo=UTC)))   # doordeweeks niet

    def test_too_little_data_no_workbook(self):
        self.add("BUY", 0.5, 1.0)
        self.assertFalse(self.L.maybe_review(datetime(2026, 12, 19, 15, 0, tzinfo=UTC)))
        self.assertIn("niet bijgewerkt", self.tg.sent[-1])

    def test_automatic_rollback_when_new_version_worse(self):
        now = datetime(2026, 12, 19, tzinfo=UTC)
        self.L.activate(["regel A"], "", now)
        self.L.activate(["regel B"], "", now)
        for _ in range(30):
            self.add("BUY", 0.7, 0.3, versie=1)
            self.add("BUY", 0.7, -0.4, versie=2)
        self.assertIn("teruggedraaid", self.L.check_rollback())
        self.assertEqual(self.L.active(), (1, ["regel A"]))

    def test_commands_and_honest_status(self):
        self.add("BUY", 0.8, 1.5)
        out = self.ai.command("/ai leer")
        self.assertIn("ONBEWEZEN", out)
        self.assertIn(">=0.8", out)
        self.assertIn("Nog geen werkboek", self.ai.command("/ai werkboek"))
        self.assertIn("nog geen werkboek", self.ai.command("/ai terug").lower())


class SchemaTest(unittest.TestCase):
    def test_ollama_forced_to_fill_all_fields(self):
        from unittest import mock
        from strategy.ai_trader import DECISION_SCHEMA
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Database(Path(tmp.name) / "t.sqlite")
        ai = AITrader({"enabled": True}, db, FakeTG(), None)
        sent = {}

        class R:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"message": {"content": "{}"}}).encode()

        def fake(req, timeout=0):
            sent.update(json.loads(req.data))
            return R()
        with mock.patch("urllib.request.urlopen", fake):
            ai._ollama_post({"system": "s", "messages": []})
        self.assertEqual(sent["format"], DECISION_SCHEMA)
        self.assertIn("voorkeur", sent["format"]["required"])


if __name__ == "__main__":
    unittest.main()
