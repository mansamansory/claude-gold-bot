import json
import unittest
import urllib.error
from unittest import mock

from news.feed import NewsService, parse_rss


class TestNewsSources(unittest.TestCase):
    def test_fxstreet_replaced(self):
        cfg = json.load(open("config/settings.json"))
        feeds = json.dumps(cfg)
        self.assertNotIn("fxstreet", feeds.lower())
        self.assertIn("investinglive.com/feed/news", feeds)

    def test_investinglive_sample_parses(self):
        hs = parse_rss(open("tests/fixtures/investinglive_sample.xml", "rb").read(), "investingLive")
        self.assertEqual(len(hs), 2)
        self.assertTrue(hs[0].title.startswith("The US treasury"))

    def test_403_backoff_after_three(self):
        calls = []

        def fetch(url):
            calls.append(url)
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        f = NewsService.__new__(NewsService)
        f._fetch, f._skip_until, f._refused = fetch, {}, {}
        for _ in range(5):
            with self.assertRaises(Exception):
                f._get("bron", "https://x")
        self.assertEqual(len(calls), 3)          # 4e en 5e keer overgeslagen
