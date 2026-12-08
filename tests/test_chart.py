import struct
import unittest
import zlib
from datetime import datetime, timedelta, timezone

from core.models import Candle, Position
from telegram.chart_png import render


def candles(n=96):
    t0, px, out = datetime(2026, 12, 8, tzinfo=timezone.utc), 3650.0, []
    for i in range(n):
        o = px; c = o + (3 if i % 3 else -4); out.append(Candle(t0 + timedelta(minutes=15 * i), o, max(o, c) + 1, min(o, c) - 1, c)); px = c
    return out


class TestChartPng(unittest.TestCase):
    def test_valid_png(self):
        png = render(candles(), [(3660, (255, 255, 255), False), (3640, (220, 60, 61), True)], [(10, 3655, (10, 172, 35), True)])
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        w, h = struct.unpack(">II", png[16:24])
        self.assertEqual((w, h), (900, 500))
        idat = png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8]
        self.assertEqual(len(zlib.decompress(idat)), h * (1 + w * 3))

    def test_empty(self):
        self.assertTrue(render([]).startswith(b"\x89PNG"))


class TestChartCommand(unittest.TestCase):
    def test_engine_chart(self):
        from tests.test_core import make_engine
        eng, br = make_engine("SIGNAL_ONLY")
        br._candles["M15"] = candles()
        br._pos[1] = Position(1, "BUY", 0.01, 3660.0, 3640.0, 3700.0, eng.magic, "x", 4.2)
        png, cap = eng.chart("/grafiek")
        self.assertTrue(png and png.startswith(b"\x89PNG"))
        self.assertIn("BUY 0.01 @ 3660.00", cap)
        png, cap = eng.chart("/grafiek h1")
        self.assertIsNone(png)          # simulator heeft geen H1-candles → nette melding
        self.assertIn("H1", cap)


class TestSendPhoto(unittest.TestCase):
    def test_multipart_body(self):
        from unittest import mock
        from telegram.client import TelegramClient
        tg = TelegramClient("TOKEN", "42")
        seen = {}

        class R:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b'{"ok": true}'

        def fake(req, timeout=0):
            seen["url"], seen["body"], seen["ct"] = req.full_url, req.data, req.headers.get("Content-type")
            return R()
        with mock.patch("urllib.request.urlopen", fake):
            self.assertTrue(tg.send_photo(b"\x89PNGdata", "bijschrift"))
        self.assertTrue(seen["url"].endswith("/sendPhoto"))
        self.assertIn(b'name="photo"; filename="grafiek.png"', seen["body"])
        self.assertIn(b"\x89PNGdata", seen["body"])
        self.assertIn("multipart/form-data; boundary=", seen["ct"])
