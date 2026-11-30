import tempfile
import unittest
from pathlib import Path

from core import market
from core.lock import SingleInstance
from tests.test_core import make_engine


class StabilityTests(unittest.TestCase):
    def test_second_process_refused(self):
        p = Path(tempfile.mkdtemp()) / "bot.lock"
        a, b = SingleInstance(p), SingleInstance(p)
        self.assertTrue(a.acquire())
        self.assertFalse(b.acquire())   # tweede bot mag niet starten
        a.release()
        self.assertTrue(b.acquire())
        b.release()

    def test_disconnect_alert_backoff_and_recovery(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        e.step()
        self.assertEqual(e.status, market.OPEN)
        br.connected = False
        connects = []
        br.connect = lambda: connects.append(1) or br.connected
        for _ in range(3):
            e.step()
        self.assertEqual(e.status, market.DISCONNECTED)
        self.assertTrue(any("DATAPROBLEEM" in m for m in e.tg.sent))
        self.assertEqual(len(connects), 1)  # backoff: niet elke cyclus opnieuw verbinden
        br.connected = True
        e.step()
        self.assertTrue(any("VERBINDING HERSTELD" in m for m in e.tg.sent))
        self.assertEqual(e.status, market.OPEN)

    def test_server_outage_with_live_terminal_does_not_relogin(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        e.step()
        br.connected, br.term_alive = False, True
        connects = []
        br.connect = lambda: connects.append(1) or br.connected
        for _ in range(5):
            e.step()
        self.assertEqual(e.status, market.DISCONNECTED)
        self.assertEqual(connects, [])          # geen nieuwe login zolang de terminal zelf herstelt
        br.connected = True
        e.step()
        self.assertEqual(e.status, market.OPEN)
        self.assertTrue(any("VERBINDING HERSTELD" in m for m in e.tg.sent))

    def test_server_outage_longer_than_wait_does_relogin(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        e.step()
        br.connected, br.term_alive = False, True
        connects = []
        br.connect = lambda: connects.append(1) or br.connected
        e.step()
        e.disconnected_since -= e.TERMINAL_WAIT_S + 1   # 10 min voorbij
        e.step()
        self.assertEqual(len(connects), 1)

    def test_news_source_backoff_after_429(self):
        import urllib.error
        from news.feed import NewsService
        calls = []

        def fetch(url):
            calls.append(url)
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", None, None)
        cfg = {"calendar_url": "http://kal", "rss_feeds": [{"name": "G", "url": "http://g"}]}
        svc = NewsService(cfg, fetch=fetch)
        svc.refresh()
        svc.refresh()   # tweede keer: beide bronnen in backoff → geen nieuwe aanvragen
        self.assertEqual(calls, ["http://kal", "http://g"])

    def test_pause_survives_restart(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.startup()
        e.handle_command("/pause")
        from core.engine import Engine
        e2 = Engine(e.cfg, br, e.db, e.tg, e.strategy, e.risk)  # zelfde database = herstart
        self.assertTrue(e2.paused)

    def test_telegram_down_does_not_stop_engine(self):
        e, br = make_engine("SIGNAL_ONLY")
        e.tg.send = lambda *a, **k: False  # Telegram onbereikbaar
        e.startup()
        e.step()
        self.assertEqual(e.status, market.OPEN)


    def test_undelivered_telegram_message_is_queued_and_sent_later(self):
        from telegram.client import TelegramClient
        tg = TelegramClient("token", "1")
        sent, online = [], {"v": False}

        def post(text):
            if not online["v"]:
                raise OSError("geen internet")
            sent.append(text)
            return True
        tg._post = post
        import telegram.client as tc
        orig = tc.time.sleep
        tc.time.sleep = lambda *_: None
        try:
            self.assertFalse(tg.send("DATAPROBLEEM"))
            self.assertEqual(len(tg.outbox), 1)
            online["v"] = True
            self.assertTrue(tg.send("VERBINDING HERSTELD"))
        finally:
            tc.time.sleep = orig
        self.assertEqual(tg.outbox, [])
        self.assertEqual(sent[0], "VERBINDING HERSTELD")
        self.assertIn("vertraagd", sent[1])
        self.assertIn("DATAPROBLEEM", sent[1])


if __name__ == "__main__":
    unittest.main()
