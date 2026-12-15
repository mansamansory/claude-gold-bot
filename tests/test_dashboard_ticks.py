"""Live koers in het dashboard: elke nieuwe tick via Server-Sent Events (eigenaar 15-12-2026)."""
import json
import threading
import time
import unittest
import urllib.request
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer

from tests.test_dashboard import candles, make_db
from tools import dashboard as dash


class TickStreamTest(unittest.TestCase):
    def test_new_ticks_are_pushed_once_each(self):
        src = dash.StaticSource({"M15": candles()})
        src.t = (datetime(2026, 12, 15, 14, 0, 5, tzinfo=timezone.utc), 3700.10, 3700.30)
        db = make_db()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), dash.make_handler(src, db))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def change():
                time.sleep(0.6)
                src.t = (datetime(2026, 12, 15, 14, 0, 6, tzinfo=timezone.utc), 3700.55, 3700.75)
            threading.Thread(target=change, daemon=True).start()
            r = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/ticks?max_s=2", timeout=10)
            self.assertIn("text/event-stream", r.headers.get("Content-Type"))
            body = r.read().decode()
        finally:
            srv.shutdown()
            srv.server_close()
        ticks = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
        self.assertEqual([t["bid"] for t in ticks], [3700.10, 3700.55])      # elke nieuwe koers precies één keer
        self.assertEqual(ticks[1]["t"] - ticks[0]["t"], 1)                    # tijd mee (NL-klok voor de grafiek)

    def test_pages_use_live_stream(self):
        from pathlib import Path
        for page in ("dashboard.html", "mobile.html"):
            s = (Path(dash.__file__).with_name(page)).read_text(encoding="utf-8")
            self.assertIn('new EventSource("/api/ticks")', s)
            self.assertIn("series.update", s)
            self.assertIn("mergeLast(c)", s)


if __name__ == "__main__":
    unittest.main()
