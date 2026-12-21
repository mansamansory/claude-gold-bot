import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import kantoor2 as k2

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def snap(pos=(), gesloten=(), saldo=10000.0, equity=10000.0):
    return {"verbonden": True, "account": {"saldo": saldo, "equity": equity},
            "posities": list(pos), "gesloten": list(gesloten)}


def pos(t, robot="K2_GroteBar", sl=3600.0, tp=3700.0):
    return {"ticket": t, "side": "BUY", "volume": 0.01, "open": 3650.0, "sl": sl, "tp": tp, "robot": robot,
            "tijd_utc": NOW.isoformat()}


def bars(n=60, groot=False):
    out = []
    for i in range(n):
        o = 3600.0 + i
        out.append({"time": 1000 + i * 14400, "utc": (NOW - timedelta(hours=4 * (n - 1 - i))).isoformat(),
                    "open": o, "high": o + 6, "low": o - 4, "close": o + 2})
    if groot:
        out[-2]["close"] = out[-2]["open"] + 40; out[-2]["high"] = out[-2]["close"] + 1
    return out


class TakTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.t = k2.K2Tak(Path(self.d.name))

    def tearDown(self):
        self.t.db.close(); self.d.cleanup()

    def test_first_run_is_silent_then_reports_open_and_close_with_R(self):
        r = self.t.stap(snap([pos(1)], [{"ticket": 9, "deal": 90, "volume": 0.01, "prijs": 1, "winst": 5}]), None, NOW)
        self.assertEqual(len(r["berichten"]), 1)                       # alleen 'tak gestart'
        r = self.t.stap(snap([pos(1), pos(2)]), None, NOW)
        self.assertIn("Nieuwe positie", r["berichten"][0])
        r = self.t.stap(snap([pos(1)], [{"ticket": 2, "deal": 20, "volume": 0.01, "prijs": 3700.0, "winst": 50.0,
                                         "reden": "TP"}]), None, NOW)
        self.assertIn("+1.00 R", r["berichten"][0])                    # risico 50 USD → 50 winst = 1 R
        self.assertEqual(self.t.bewijs()["n"], 1)
        r = self.t.stap(snap([pos(1)], [{"ticket": 2, "deal": 20, "volume": 0.01, "prijs": 3700.0, "winst": 50.0}]), None, NOW)
        self.assertEqual(r["berichten"], [])                           # dezelfde deal niet twee keer

    def test_warns_on_position_without_stop(self):
        self.t.stap(snap(), None, NOW)
        r = self.t.stap(snap([pos(3, sl=None)]), None, NOW)
        self.assertIn("ZONDER stop-loss", r["berichten"][0])

    def test_daily_stop_alerts_but_does_not_close_by_default(self):
        self.t.stap(snap(), None, NOW)
        r = self.t.stap(snap(equity=9650.0), None, NOW)                # 3,5 % → waarschuwing
        self.assertTrue(any("dagverlies" in m for m in r["berichten"]))
        r = self.t.stap(snap([pos(1)], equity=9580.0), None, NOW)      # 4,2 % → stop
        self.assertTrue(any("VEILIGHEIDSSTOP" in m for m in r["berichten"]))
        self.assertFalse(r["sluit_alles"])
        r = self.t.stap(snap(equity=10000.0), None, NOW + timedelta(days=1))
        self.assertTrue(any("vervallen" in m for m in r["berichten"]))
        self.assertIsNone(self.t.st["stop"])

    def test_stop_closes_only_when_enabled(self):
        t = k2.K2Tak(Path(self.d.name) / "b", {"sluit_posities_bij_stop": True})
        t.stap(snap(), None, NOW)
        r = t.stap(snap([pos(1)], equity=9100.0), None, NOW)          # totaal 9 % ≥ 8 %
        self.assertTrue(r["sluit_alles"])
        self.assertIn("/k2_reset", "".join(r["berichten"]))
        self.assertIn("opgeheven", t.reset_stop("test"))
        t.db.close()

    def test_shadow_signal_and_parity(self):
        self.assertIsNone(k2.grotebar_signaal(bars(), k2.DEFAULT))
        self.assertIsNotNone(k2.grotebar_signaal(bars(groot=True), k2.DEFAULT))
        self.t.stap(snap(), bars(groot=True), NOW)                     # engine ziet een instap
        self.t.stap(snap([pos(5)]), bars(groot=True), NOW)             # EA opent er ook een
        b2 = bars(groot=True); b2.append({**b2[-1], "time": b2[-1]["time"] + 14400})
        self.t.stap(snap([pos(5)]), b2, NOW)                           # volgende candle → afronden
        self.assertEqual(self.t.st["schaduw"]["beide"], 1)

    def test_status_text(self):
        r = self.t.stap(snap(), None, NOW)
        txt = k2.status_tekst(r["status"], NOW)
        self.assertIn("KANTOOR 2", txt); self.assertIn("geen (alleen bewaken)", txt)
        self.assertIn("draait nog niet", k2.status_tekst(None, NOW))


if __name__ == "__main__":
    unittest.main()
