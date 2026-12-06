"""G1-OBSERVATIE — weekend-hold-kandidaat (onderzoeksronde 6, 06-12-2026), vooruit gemeten. PLAATST NOOIT ORDERS.

Regels = exact hypothese G1 uit research/edge_scan6.py (vooraf vastgelegd, niet tunen!):
  - instap vrijdag 21:00–21:14 servertijd (≈ 20:00 NL) tegen de actuele ASK;
  - uit maandag vanaf 01:30 servertijd (≈ 00:30 NL) tegen de BID (eerste moment dat de markt open is t/m 01:44);
  - geen stop (zoals onderzocht); resultaat in % = (uit_bid / in_ask − 1) × 100 − commissie 0,07/ask − 1 nacht swap
    (0,766 USD/oz op 3650 = 0,021%).
Gemist instapvenster = weekend telt niet mee. Gemiste uitstap → achteraf uit M1 (open van de bar ≥ 01:30 server),
anders ONVOLLEDIG. Onderzoek 2003-2024: +0,05% per weekend; ontwikkeling t 4,2, validatie ≈ 0, test t 2,4.
Pas na ruim voldoende weekenden (≥ 26) én akkoord eigenaar mag hier ooit iets mee gedaan worden.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from core.timeutil import fmt_nl, iso, parse_iso
from strategy.s1_observer import db_row, stats

log = logging.getLogger("cgb.g1")

ENTRY_FROM, ENTRY_UNTIL = 21 * 60, 21 * 60 + 15      # vrijdag, minuten servertijd
EXIT_FROM, EXIT_UNTIL = 90, 105                       # maandag
COMMISSION, SWAP_PCT = 0.07, 0.766 / 3650 * 100

SCHEMA = """CREATE TABLE IF NOT EXISTS g1_obs (week TEXT PRIMARY KEY, entry_utc TEXT, ask REAL, bid REAL,
 exit_utc TEXT, exit_bid REAL, reason TEXT, result_pct REAL)"""


class WeekendObserver:
    def __init__(self, db, tg, symbol: str = "XAUUSD"):
        self.db, self.tg, self.symbol = db, tg, symbol
        db.conn.execute(SCHEMA)
        db.conn.commit()

    def results(self) -> list[float]:
        return [r[0] for r in self.db.conn.execute(
            "SELECT result_pct FROM g1_obs WHERE result_pct IS NOT NULL ORDER BY week")]

    def _open(self):
        return db_row(self.db, "SELECT week, entry_utc, ask, bid FROM g1_obs WHERE exit_utc IS NULL")

    def step(self, now, broker, market_open: bool) -> None:
        if not broker.clock_verified or broker.server_offset is None:
            return
        srv = now + timedelta(seconds=broker.server_offset)
        mins = srv.hour * 60 + srv.minute
        row = self._open()
        if row:
            self._monitor(row, now, srv, mins, broker, market_open)
            return
        if srv.weekday() != 4 or not (ENTRY_FROM <= mins < ENTRY_UNTIL) or not market_open:
            return
        week = srv.date().isoformat()
        if db_row(self.db, "SELECT 1 FROM g1_obs WHERE week=?", (week,)):
            return
        tick = broker.tick()
        if not tick:
            return
        self.db._x("INSERT INTO g1_obs(week,entry_utc,ask,bid) VALUES(?,?,?,?)", (week, iso(now), tick.ask, tick.bid))
        self.db.event("INFO", "G1_OBS_IN", f"{week} ask {tick.ask}")
        self.tg.send("CLAUDE GOLD BOT\n\n🔭 G1-OBSERVATIE weekend (GEEN order)\n"
                     f"Zou nu KOPEN {self.symbol} — {fmt_nl(now)}\n"
                     f"Ask {tick.ask:.2f} | spread {tick.ask - tick.bid:.2f}\n"
                     "Geen stop (zoals onderzocht). Meting sluit maandag ≈ 00:30 NL.")

    def _monitor(self, row, now, srv, mins, broker, market_open) -> None:
        week, entry_utc, ask, bid0 = row
        fri = parse_iso(week + "T00:00:00+00:00").date()
        mon = fri + timedelta(days=3)
        if srv.date() == mon and EXIT_FROM <= mins < EXIT_UNTIL and market_open:
            tick = broker.tick()
            if tick:
                self._close(row, now, tick.bid, "TIJD")
            return
        if srv.date() > mon or (srv.date() == mon and mins >= EXIT_UNTIL):
            self._reconstruct(row, broker, now, mon)

    def _reconstruct(self, row, broker, now, mon) -> None:
        week = row[0]
        off = broker.server_offset or 0
        t_exit = parse_iso(mon.isoformat() + "T00:00:00+00:00") + timedelta(minutes=EXIT_FROM, seconds=-off)
        m1 = [c for c in broker.candles("M1", 4000) if t_exit <= c.open_utc < t_exit + timedelta(minutes=15)]
        if not m1:
            self.db._x("UPDATE g1_obs SET exit_utc=?, reason=? WHERE week=?", (iso(now), "ONVOLLEDIG", week))
            self.tg.send(f"CLAUDE GOLD BOT\n\n🔭 G1-OBSERVATIE {week}: geen volledige data → telt niet mee.")
            return
        self._close(row, m1[0].open_utc, m1[0].open, "TIJD (achteraf)")

    def _close(self, row, when, exit_bid: float, reason: str) -> None:
        week, entry_utc, ask, bid0 = row
        res = (exit_bid / ask - 1) * 100 - COMMISSION / ask * 100 - SWAP_PCT
        self.db._x("UPDATE g1_obs SET exit_utc=?, exit_bid=?, reason=?, result_pct=? WHERE week=?",
                   (iso(when), exit_bid, reason, res, week))
        self.db.event("INFO", "G1_OBS_UIT", f"{week} {reason} {res:+.3f}%")
        self.tg.send("CLAUDE GOLD BOT\n\n🔭 G1-OBSERVATIE resultaat weekend " + week + "\n"
                     f"Uit {exit_bid:.2f} ({reason}) → {res:+.3f}% ({exit_bid - ask:+.2f} USD/oz vóór swap)\n"
                     + self.summary_line())

    def summary_line(self) -> str:
        s = stats(self.results())
        if not s["n"]:
            return "G1 (weekend): nog geen afgeronde metingen."
        return (f"G1 totaal: {s['n']} weekenden | gem {s['gem_R']:+.3f}% | totaal {s['totaal_R']:+.2f}% | "
                f"t {s['t']:.2f} | winst {s['winrate']:.0f}%")

    def report(self) -> str:
        return ("CLAUDE GOLD BOT\n\n🔭 G1-OBSERVATIE (weekend-hold, geen orders)\n"
                "Onderzoek 2003-2024 ≈ +0,05% per weekend; pas na ≥ 26 weekenden betekenisvol.\n" + self.summary_line())
