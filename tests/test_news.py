import json
import unittest
from datetime import datetime, timedelta, timezone

from news.feed import NewsService, parse_calendar, parse_rss, score_headline
from telegram import messages as M

UTC = timezone.utc
NOW = datetime(2026, 12, 4, 13, 10, tzinfo=UTC)  # 08:10 New York

CAL = json.dumps([
    {"title": "Non-Farm Employment Change", "country": "USD", "date": "2026-12-04T08:30:00-05:00",
     "impact": "High", "forecast": "180K", "previous": "150K"},
    {"title": "ECB Press Conference", "country": "EUR", "date": "2026-12-04T08:45:00-05:00", "impact": "High"},
    {"title": "Unemployment Claims", "country": "USD", "date": "2026-12-04T15:00:00-05:00", "impact": "Medium"},
    {"title": "FOMC Statement", "country": "USD", "date": "2026-12-09T14:00:00-05:00", "impact": "High"},
])

RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Gold rises as dollar weakens after dovish Fed remarks</title><link>https://x/1</link>
<pubDate>Fri, 04 Dec 2026 12:30:00 GMT</pubDate></item>
<item><title>Dollar strengthens as yields jump on hot inflation</title><link>https://x/2</link>
<pubDate>Fri, 04 Dec 2026 11:00:00 GMT</pubDate></item>
<item><title>Mining company reports quarterly results</title><link>https://x/3</link>
<pubDate>Fri, 04 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""

CFG = {"calendar_url": "cal", "rss_feeds": [{"name": "test", "url": "rss"}], "currencies": ["USD"],
       "blackout_impacts": ["High"], "blackout_before_min": 30, "blackout_after_min": 30,
       "headline_max_age_hours": 10_000}


def svc(cal=CAL, rss=RSS):
    data = {"cal": cal.encode() if isinstance(cal, str) else cal, "rss": rss}

    def fetch(url):
        if isinstance(data[url], Exception):
            raise data[url]
        return data[url]
    s = NewsService(CFG, fetch)
    s.refresh()
    return s


class NewsTests(unittest.TestCase):
    def test_calendar_parsed_to_utc(self):
        ev = parse_calendar(CAL)
        nfp = [e for e in ev if e.title.startswith("Non-Farm")][0]
        self.assertEqual(nfp.time_utc, datetime(2026, 12, 4, 13, 30, tzinfo=UTC))

    def test_blackout_only_high_impact_usd(self):
        s = svc()
        self.assertEqual(s.blackout(NOW).title, "Non-Farm Employment Change")      # 20 min ervoor
        self.assertIsNone(s.blackout(NOW - timedelta(hours=2)))
        self.assertIsNone(s.blackout(datetime(2026, 12, 4, 20, 0, tzinfo=UTC)))     # Medium telt niet
        self.assertEqual(s.next_event(NOW + timedelta(hours=1)).title, "FOMC Statement")

    def test_headline_sentiment_direction(self):
        self.assertGreater(score_headline("Gold rises as dollar weakens after dovish Fed remarks"), 0)
        self.assertLess(score_headline("Dollar strengthens as yields jump on hot inflation"), 0)
        self.assertEqual(score_headline("Mining company reports quarterly results"), 0)
        # rente buiten de VS telt niet (fout gezien op 27-11 in live feed)
        self.assertEqual(score_headline("Indian Rupee: Inflation pressures fuel RBI rate hike expectations"), 0)
        self.assertLess(score_headline("Fed signals rate hike as inflation persists"), 0)
        hs = parse_rss(RSS, "test")
        self.assertEqual(len(hs), 3)

    def test_feed_failure_keeps_old_data_and_never_raises(self):
        s = svc()
        s._fetch = lambda url: (_ for _ in ()).throw(OSError("geen internet"))
        snap = s.refresh()
        self.assertTrue(snap.events)          # vorige kalender behouden
        self.assertTrue(snap.errors)

    def test_briefing_text(self):
        txt = M.news_briefing(svc(), NOW, 3650.0, "OCHTENDBRIEFING")
        self.assertIn("Non-Farm", txt)
        self.assertIn("observatie", txt)
        self.assertNotIn("ECB", txt)


class EngineNewsTests(unittest.TestCase):
    def test_signal_blocked_during_blackout(self):
        from tests.test_core import make_engine
        e, b = make_engine("SIGNAL_ONLY")
        s = svc()
        ev = parse_calendar(CAL)[0]
        from core.timeutil import utc_now
        ev.time_utc = utc_now() + timedelta(minutes=10)  # NFP over 10 minuten
        s._snap.events = [ev]
        e.news = s
        e.news.start = lambda: None
        e.startup()
        e.step()
        self.assertFalse(any("VOORGESTELD" in m for m in e.tg.sent))
        rows = e.db._x("SELECT outcome FROM signals").fetchall()
        self.assertTrue(any("blackout" in r[0] for r in rows))

    def test_signal_carries_news_context_and_briefing_once(self):
        from tests.test_core import make_engine
        e, b = make_engine("SIGNAL_ONLY")
        e.news = svc()
        e.news.start = lambda: None
        e.cfg["news"] = {"briefing_times_nl": ["00:00"]}
        e.startup()
        e.step()
        e.last_eval_candle = None
        e.step()
        self.assertTrue(any("Nieuws: sentiment" in m for m in e.tg.sent))
        self.assertEqual(sum("BRIEFING" in m for m in e.tg.sent), 1)


if __name__ == "__main__":
    unittest.main()


class HostSpacingTest(unittest.TestCase):
    def test_requests_to_same_host_are_spaced(self):
        import time as _t
        from news.feed import NewsService
        calls = []

        def fetch(url):
            calls.append((url, _t.time()))
            if "kalender" in url or "cal" in url:
                return b"[]"
            return b"<rss><channel></channel></rss>"
        cfg = {"calendar_url": "https://cal.example/x.json", "seconden_tussen_zelfde_host": 0.3,
               "rss_feeds": [{"name": f"G{i}", "url": f"https://news.google.com/rss/{i}"} for i in range(3)]}
        NewsService(cfg, fetch=fetch).refresh()
        g = [t for u, t in calls if "news.google.com" in u]
        self.assertEqual(len(g), 3)
        self.assertTrue(all(b - a >= 0.29 for a, b in zip(g, g[1:])))
