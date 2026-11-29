import unittest
from datetime import datetime, timezone

from crypto.bitvavo import history, parse

H = 3_600_000


class BitvavoTests(unittest.TestCase):
    def test_parse_both_formats_sorted(self):
        rows = parse([[2 * H, "2", "3", "1", "2.5", "10"], {"timestamp": H, "open": "1", "high": "2", "low": "0.5",
                                                            "close": "1.5", "volume": "5"}])
        self.assertEqual([r[0] for r in rows], [H, 2 * H])
        self.assertEqual(rows[0][4], 1.5)

    def test_history_pages_back_and_stops(self):
        now_end = 1000 * H
        data = {t: (t, 1.0, 1.0, 1.0, 1.0, 1.0) for t in range(900 * H, now_end, H)}  # 100 candles beschikbaar
        calls = []

        def fake(market, interval, end):
            calls.append(end)
            ks = sorted(k for k in data if k < end)[-30:]   # 30 per aanvraag, vóór 'end'
            return [data[k] for k in reversed(ks)]

        import crypto.bitvavo as bv
        orig = bv.time.time
        bv.time.time = lambda: now_end / 1000
        try:
            rows = history("BTC-EUR", "1h", datetime(1970, 1, 1, tzinfo=timezone.utc), fetcher=fake, pause=0, verbose=False)
        finally:
            bv.time.time = orig
        self.assertEqual(len(rows), 100)
        self.assertEqual(rows[0][0], 900 * H)
        self.assertEqual([r[0] for r in rows], sorted(r[0] for r in rows))
        self.assertLess(len(calls), 10)


if __name__ == "__main__":
    unittest.main()
