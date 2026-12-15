"""Signaalkanaal meten: berichten lezen, signalen herkennen, goud op papier narekenen, nooit orders."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.models import Candle
from data.db import Database
from news.kanaal_signalen import KanaalVolger, kanaal_lines, parse_page, parse_signal

T0 = datetime(2026, 12, 15, 13, 53, tzinfo=timezone.utc)


def msg(post, ts, text):
    return (f'<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="FEROFX_FREEGROUP/{post}">'
            f'<div class="tgme_widget_message_text js-message_text" dir="auto">{text}</div>'
            f'<a class="tgme_widget_message_date" href="#"><time datetime="{ts.isoformat()}" class="time">x</time></a>'
            f'</div></div>')


def reply(post, ts, quoted, text):
    return (f'<div class="tgme_widget_message" data-post="FEROFX_FREEGROUP/{post}">'
            f'<a class="tgme_widget_message_reply"><div class="tgme_widget_message_text js-message_reply_text">{quoted}'
            f'</div></a><div class="tgme_widget_message_text js-message_text" dir="auto">{text}</div>'
            f'<time datetime="{ts.isoformat()}"></time></div>')


PAGE = (msg(1, T0, "Sell NOW XAUUSD @ 3700.50<br/>SL @ 3712.00<br/>TP @ 3680.00")
        + msg(2, T0, "Sell NOW EURCAD @ 1.55113 SL @ 1.55746 TP @ 1.53819")
        + msg(3, T0, "XAUUSD 3RD TRADE OF THE DAY <b>+75PIPS</b> ✅")
        + msg(4, T0, "VIP access requires payment after January 1 &amp; 100% deposit bonus")
        + msg(5, T0, "BUY GOLD 3690-3694 SL 3684 TP1 3700 TP2 3710"))


class Broker:
    def __init__(self, path):
        self.path = path

    def candles_range(self, tf, a, b):
        out, t = [], a
        for p in self.path:
            if t >= b:
                break
            out.append(Candle(t, p, p + 0.5, p - 0.5, p, 0))
            t += timedelta(minutes=1)
        return out


class KanaalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Database(Path(self.tmp.name) / "t.sqlite")
        self.k = KanaalVolger(self.db, {"kanalen": ["FEROFX_FREEGROUP"]}, fetch=lambda url: PAGE)

    def test_parse(self):
        ms = parse_page(PAGE, "FEROFX_FREEGROUP")
        self.assertEqual([m["post"].split("/")[1] for m in ms], ["1", "2", "3", "4", "5"])
        self.assertIn("SL @ 3712.00", ms[0]["tekst"])
        self.assertEqual(parse_signal(ms[0]["tekst"]), {"kant": "SELL", "symbool": "XAUUSD", "instap": 3700.5,
                                                        "sl": 3712.0, "tp": 3680.0})
        self.assertEqual(parse_signal(ms[4]["tekst"])["instap"], 3692.0)       # zone → midden, GOLD → XAUUSD
        self.assertIsNone(parse_signal("Sell NOW XAUUSD @ 3700 SL @ 3690 TP @ 3680"))   # stop aan verkeerde kant

    def test_ingest_kinds_and_no_duplicates(self):
        self.assertEqual(self.k.ingest("FEROFX_FREEGROUP", PAGE), 5)
        self.assertEqual(self.k.ingest("FEROFX_FREEGROUP", PAGE), 0)
        kinds = dict(self.db.conn.execute("SELECT post, soort FROM kanaal_berichten").fetchall())
        self.assertEqual(kinds["FEROFX_FREEGROUP/3"], "claim")
        self.assertEqual(kinds["FEROFX_FREEGROUP/4"], "overig")
        st = dict(self.db.conn.execute("SELECT post, status FROM kanaal_signalen").fetchall())
        self.assertEqual(st["FEROFX_FREEGROUP/2"], "ander symbool")

    def test_score_from_market_price_stop_first(self):
        self.k.ingest("FEROFX_FREEGROUP", PAGE)
        # SELL-signaal; markt bij posten 3701, stijgt naar 3712.5 → stop eerst
        self.k.score(T0 + timedelta(hours=2), Broker([3701 + i * 0.5 for i in range(40)]))
        r, mi = self.db.conn.execute("SELECT r, instap_markt FROM kanaal_signalen WHERE post='FEROFX_FREEGROUP/1'")\
            .fetchone()
        self.assertEqual((r, mi), (-1.0, 3701))
        self.assertTrue(any("FEROFX_FREEGROUP" in x for x in kanaal_lines(self.db.conn)))

    def test_quoted_signal_in_result_post_is_not_a_new_signal(self):
        page = (reply(10, T0 + timedelta(hours=3), "Sell NOW XAUUSD @ 3700.50 SL @ 3712.00 TP @ 3680.00",
                      "XAUUSD running at +120PIPS")
                + msg(11, T0 + timedelta(hours=4), "Sell NOW EURCAD @ 1.55113 SL @ 1.55746 TP @ 1.53819"))
        self.k.ingest("FEROFX_FREEGROUP", PAGE)
        self.k.ingest("FEROFX_FREEGROUP", page)
        kinds = dict(self.db.conn.execute("SELECT post, soort FROM kanaal_berichten").fetchall())
        self.assertEqual(kinds["FEROFX_FREEGROUP/10"], "claim")                  # citaat telt niet als signaal
        n = self.db.conn.execute("SELECT COUNT(*) FROM kanaal_signalen WHERE symbool='EURCAD'").fetchone()[0]
        self.assertEqual(n, 1)                                                   # herhaald signaal één keer

    def test_step_throttles_and_survives_offline(self):
        calls = []
        k = KanaalVolger(self.db, {"kanalen": ["FEROFX_FREEGROUP"], "interval_minuten": 5},
                         fetch=lambda url: calls.append(url) or (_ for _ in ()).throw(OSError("offline")))
        k.step(T0, Broker([3700]))
        k.step(T0 + timedelta(minutes=2), Broker([3700]))
        k.step(T0 + timedelta(minutes=6), Broker([3700]))
        self.assertEqual(len(calls), 2)                                          # elke 5 min, fout breekt niets


if __name__ == "__main__":
    unittest.main()
