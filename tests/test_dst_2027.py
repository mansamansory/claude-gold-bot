"""Fase 7: gesimuleerde zomertijdwissel maart 2027 (VS: tweede zondag maart = 14-03-2027; EU: 28-03-2027). Controleert dat alle tijdregels in het 'gat' tussen VS en EU kloppen.
NB: de live verificatie volgt bij de echte wissel; deze test zet het punt op GETEST."""
import unittest
from datetime import datetime, timedelta, timezone

from core.timeutil import NL_TZ, NY_TZ, ServerClock, ny_close_offset, server_epoch_to_utc_ny_close, to_nl
from tests.test_s1_observer import h1_candles, setup

UTC = timezone.utc


class Dst2027(unittest.TestCase):
    def test_transition_dates(self):
        # VS: tweede zondag van maart 2027 = 14-03, 02:00 lokaal (07:00 UTC)
        self.assertEqual(ny_close_offset(datetime(2027, 3, 14, 6, 59, tzinfo=UTC)), 7200)
        self.assertEqual(ny_close_offset(datetime(2027, 3, 14, 7, 0, tzinfo=UTC)), 10800)
        # EU: laatste zondag van maart 2027 = 28-03, 01:00 UTC
        self.assertEqual(to_nl(datetime(2027, 3, 28, 0, 59, tzinfo=UTC)).utcoffset(), timedelta(hours=1))
        self.assertEqual(to_nl(datetime(2027, 3, 28, 1, 0, tzinfo=UTC)).utcoffset(), timedelta(hours=2))

    def test_gap_weeks_presentation(self):
        # NY-opening 09:30: normaal 15:30 NL, in het gat (15–26 maart) 14:30 NL, daarna weer 15:30
        def ny_open_nl(day):
            return datetime(2027, 3, day, 9, 30, tzinfo=NY_TZ).astimezone(NL_TZ).strftime("%H:%M")
        self.assertEqual(ny_open_nl(12), "15:30")
        self.assertEqual(ny_open_nl(15), "14:30")
        self.assertEqual(ny_open_nl(26), "14:30")
        self.assertEqual(ny_open_nl(29), "15:30")

    def test_server_clock_follows_switch(self):
        c = ServerClock(required_samples=3)
        t = datetime(2027, 3, 12, 20, tzinfo=UTC).timestamp()          # vrijdag vóór de wissel
        for k in range(4):                                             # 1e tick is nooit 'vers'
            c.observe(t + 7200 + k, t + k)
        self.assertEqual(c.offset_seconds, 7200)
        t2 = datetime(2027, 3, 14, 22, 5, tzinfo=UTC).timestamp()      # zondagavond heropening
        c.observe(t2 + 10800, t2)
        self.assertFalse(c.verified)                                   # eerst opnieuw bevestigen
        c.observe(t2 + 10800 + 1, t2 + 1)
        c.observe(t2 + 10800 + 2, t2 + 2)
        self.assertEqual(c.offset_seconds, 10800)
        self.assertEqual(c.changes, 1)

    def test_historic_server_times_around_switch(self):
        # vrijdag 12-03 22:00 server (winter, +2) en maandag 15-03 22:00 server (zomer, +3)
        fri = datetime(2027, 3, 12, 22, 0, tzinfo=UTC).timestamp()
        mon = datetime(2027, 3, 15, 22, 0, tzinfo=UTC).timestamp()
        self.assertEqual(server_epoch_to_utc_ny_close(fri), datetime(2027, 3, 12, 20, 0, tzinfo=UTC))
        self.assertEqual(server_epoch_to_utc_ny_close(mon), datetime(2027, 3, 15, 19, 0, tzinfo=UTC))

    def test_s1_window_in_gap_weeks(self):
        # Maandag 15-03-2027: offset +3u → 01:30 server = 22:30 UTC zondag = 23:30 NL (NL nog wintertijd)
        entry = datetime(2027, 3, 14, 22, 30, tzinfo=UTC)
        obs, b, db, tg = setup(offset=10800)
        b.set_candles("H1", h1_candles(entry))
        b.set_tick(3650.0, 3650.2)
        obs.step(entry - timedelta(minutes=1), b, True)                # 01:29 server: nog niet
        self.assertEqual(tg.sent, [])
        obs.step(entry, b, True)
        self.assertEqual(sum("Zou nu KOPEN" in m for m in tg.sent), 1)
        self.assertEqual(to_nl(entry).strftime("%H:%M"), "23:30")
        b.set_tick(3655.0, 3655.2)
        obs.step(entry + timedelta(minutes=149), b, True)              # 03:59 server = 01:59 NL
        self.assertEqual(len(obs.results()), 1)
        self.assertEqual(b.sent_orders, [])


if __name__ == "__main__":
    unittest.main()
