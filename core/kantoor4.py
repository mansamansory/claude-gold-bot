"""KANTOOR 4 — oefenkantoor op papier met eigen kas en eigen regels (opdracht eigenaar 23-12-2026 13:09). PLAATST NOOIT ORDERS.

Doel: leren om +$3.600 per periode (core/doel.py) consistent te halen. Eigen kas $10.000, 1% risico per trade (keuze eigenaar).
Eigen database data/k4/k4.sqlite; de database van kantoor 1 wordt alleen gelezen. Kantoor 1, 2 en 3 merken hier niets van.

Kennis (bronnen): AI, AI-B, DAG, AIDAG, G1, W3, TL en R (uitgevoerde signalen van kantoor 1), WT (weektrend-meting),
GB (GroteBar-regel van kantoor 2, zelf uitgerekend) en ARENA-<speler> (kandidaten uit de oefenarena).

Regels (vast; na de start 3 maanden of 100 trades niet wijzigen):
1. Elk signaal wordt gemeten (ook als het niet in de kas komt); max 1 open per bron + richting.
2. Leren: per bron + richting tellen de laatste 50 metingen in R na kosten. Onder 20 metingen = PROEF (mag handelen).
   Daarna alleen handelen als het gemiddelde boven 0 ligt; anders PAUZE. Meten gaat door, dus herstel gaat vanzelf.
3. Kas: 1% risico, max 4 posities waarvan max 3 dezelfde kant op, totale waarde max 10x de kas.
4. Dagrem: 3% onder de dagstart = die dag geen nieuwe posities. Perioderem: 10% onder het begin = de rest van de periode niet.
5. Verlies terugwinnen met grotere inzet bestaat niet: het risico blijft altijd 1%.
Uitstap: stop en doel van de bron (stop eerst), de sluitmelding van de bron, of de maximale looptijd.
"""
from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timedelta
from types import SimpleNamespace

from core.doel import Doel
from core.kantoor2 import grotebar_signaal
from core.timeutil import iso, parse_iso, to_nl

log = logging.getLogger("cgb.k4")

START, RISICO_PCT, MAX_POS, MAX_KANT, MAX_WAARDE = 10_000.0, 1.0, 4, 3, 10.0
DAGREM_PCT, PERIODEREM_PCT, PROEF_N, VENSTER_N = 3.0, 10.0, 20, 50
COMMISSIE_LOT, SWAP = 7.0, {"BUY": -0.766 / 3650, "SELL": 0.251 / 3650}
VERS = timedelta(minutes=3)
MAX_DUUR = timedelta(days=10)
GB = {"body_atr": 1.75, "sl_atr": 2.3, "tp_atr": 1.6}
GB_BARS, GB_LAAG = 12, 30
SCHEMA = """CREATE TABLE IF NOT EXISTS k4_trades (id INTEGER PRIMARY KEY AUTOINCREMENT, bron TEXT, kant TEXT, ref TEXT, echt INTEGER,
 waarom TEXT, open_utc TEXT, open_px REAL, dist REAL, sl REAL, tp REAL, lots REAL, tot_utc TEXT, laatste TEXT,
 sluit_utc TEXT, sluit_px REAL, reden TEXT, r REAL, usd REAL)"""
KOL = ("id", "bron", "kant", "ref", "echt", "open_utc", "open_px", "dist", "sl", "tp", "lots", "tot_utc", "laatste")


def nachten(a, b) -> int:
    n = 0
    while a < b:
        n += 3 if a.weekday() == 2 else 1 if a.weekday() < 5 else 0
        a += timedelta(days=1)
    return n


class Kantoor4:
    def __init__(self, db, bron_db, tg, cfg: dict | None = None):
        self.db, self.k1, self.tg = db, bron_db, tg
        self.cfg = cfg or {}
        db.conn.execute(SCHEMA)
        db.conn.commit()
        self.doel = Doel(db, tg, {**self.cfg, "start_usd": START, "naam": "KANTOOR 4 (papier)",
                                  "start_tekst": "Kantoor 4 begint met $ 10.000 op papier."},
                         f"{RISICO_PCT}|{MAX_POS}|{MAX_KANT}|{MAX_WAARDE}|{DAGREM_PCT}|{PERIODEREM_PCT}|{PROEF_N}|{VENSTER_N}")
        self._minuut = None
        self.prijs = None
        if db.get("k4_signaal") is None:                 # begin schoon: oude signalen van kantoor 1 tellen niet mee
            for key, tab in (("k4_signaal", "signals"), ("k4_arena", "arena_trades")):
                db.set(key, self._k1(f"SELECT IFNULL(MAX(id),0) FROM {tab}", vast=0))
            db.set("k4_wt", [r[0] for r in self._k1("SELECT sig FROM wt_obs", alles=True)])

    # ------------------------------------------------------------ hulp
    def _k1(self, sql, args=(), alles=False, vast=None):
        """Alleen lezen uit kantoor 1; een tabel die (nog) niet bestaat geeft niets."""
        try:
            cur = self.k1.conn.execute(sql, args)
            if alles:
                return cur.fetchall()
            r = cur.fetchone()
            return r[0] if r else vast
        except Exception:  # noqa: BLE001
            return [] if alles else vast

    def _open(self, echt=None) -> list[dict]:
        q = f"SELECT {','.join(KOL)} FROM k4_trades WHERE sluit_utc IS NULL" + (" AND echt=1" if echt else "")
        return [dict(zip(KOL, r)) for r in self.db.conn.execute(q).fetchall()]

    def _netto(self, p, px, wanneer) -> tuple[float, float]:
        """(R, USD) na commissie en swap."""
        d = (px - p["open_px"]) if p["kant"] == "BUY" else (p["open_px"] - px)
        n = nachten(self._srv(parse_iso(p["open_utc"])).date(), self._srv(wanneer).date())
        per_oz = d - COMMISSIE_LOT / 100 + SWAP[p["kant"]] * p["open_px"] * n
        return per_oz / p["dist"], per_oz * 100 * (p["lots"] or 0)

    def _srv(self, t):
        return (t + timedelta(seconds=self.off)).replace(tzinfo=None)

    off = 0

    def saldo(self) -> float:
        return START + (self.db.conn.execute("SELECT IFNULL(SUM(usd),0) FROM k4_trades WHERE echt=1 AND sluit_utc IS NOT NULL").fetchone()[0])

    def equity(self, now) -> float:
        z = 0.0
        if self.prijs:
            for p in self._open(echt=True):
                z += self._netto(p, self.prijs[0] if p["kant"] == "BUY" else self.prijs[1], now)[1]
        return self.saldo() + z

    # ------------------------------------------------------------ leren
    def oordeel(self, bron, kant) -> tuple[str, int, float]:
        r = [x[0] for x in self.db.conn.execute("SELECT r FROM k4_trades WHERE bron=? AND kant=? AND r IS NOT NULL ORDER BY id DESC LIMIT ?",
                                                (bron, kant, VENSTER_N)).fetchall()]
        g = sum(r) / len(r) if r else 0.0
        return ("PROEF" if len(r) < PROEF_N else "AAN" if g > 0 else "PAUZE"), len(r), g

    # ------------------------------------------------------------ hoofdstap
    def step(self, now, broker, market_open: bool) -> None:
        if not market_open or not broker.clock_verified or broker.server_offset is None:
            return
        m = now.replace(second=0, microsecond=0)
        if m == self._minuut:
            return
        tick = broker.tick()
        if not tick:
            return
        self._minuut, self.off, self.prijs = m, broker.server_offset, (tick.bid, tick.ask)
        if not self.doel._s().get("begin"):              # periode 1 begint vóór de eerste positie, precies op $10.000
            self.doel.step(now, SimpleNamespace(balance=START, equity=START))
            self.doel._minuut = None
        self._volg(now, broker, tick)
        self._bronnen(now, broker, tick)
        eq = self.equity(now)
        dag = self._srv(now).date().isoformat()
        if (self.db.get("k4_dag") or {}).get("dag") != dag:
            self.db.set("k4_dag", {"dag": dag, "start": eq})
        self.doel.step(now, SimpleNamespace(balance=self.saldo(), equity=eq))
        nl = to_nl(now)
        if nl.hour * 60 + nl.minute >= 21 * 60 + 35 and self.db.get("k4_dagbericht") != nl.date().isoformat():
            self.db.set("k4_dagbericht", nl.date().isoformat())
            self.tg.send(self.report(now))

    # ------------------------------------------------------------ open posities
    def _volg(self, now, broker, tick) -> None:
        pos = self._open()
        if not pos:
            return
        oudste = min(parse_iso(p["laatste"]) for p in pos)
        n = min(15_000, int((now - oudste).total_seconds() / 60) + 5)
        m1 = [c for c in broker.candles("M1", n) if c.open_utc + timedelta(minutes=1) <= now]
        sp = max(0.0, tick.ask - tick.bid)
        for p in pos:
            if p["bron"] == "WT":
                w = self._k1("SELECT stop, exit_utc FROM wt_obs WHERE sig=?", (p["ref"],), alles=True)
                if w and w[0][0]:
                    p["sl"] = max(p["sl"], w[0][0])
            koop, vanaf, tot = p["kant"] == "BUY", parse_iso(p["laatste"]), parse_iso(p["tot_utc"])
            uit = None
            for c in m1:
                if c.open_utc <= vanaf:
                    continue
                e = 0.0 if koop else sp                         # verkopen sluiten op de ask
                o, h, l = c.open + e, c.high + e, c.low + e
                if c.open_utc >= tot:
                    uit = (c.open_utc, o, "TIJD")
                elif (o <= p["sl"]) if koop else (o >= p["sl"]):
                    uit = (c.open_utc, o, "STOP (gat)")
                elif (l <= p["sl"]) if koop else (h >= p["sl"]):
                    uit = (c.open_utc, p["sl"], "STOP")
                elif p["tp"] and ((h >= p["tp"]) if koop else (l <= p["tp"])):
                    uit = (c.open_utc, p["tp"], "DOEL")
                if uit:
                    break
                p["laatste"] = iso(c.open_utc)
            if not uit and self._bron_sluit(p):
                uit = (now, tick.bid if koop else tick.ask, "BRON SLUIT")
            if uit:
                self._sluit(p, *uit)
            else:
                self.db._x("UPDATE k4_trades SET laatste=?, sl=? WHERE id=?", (p["laatste"], p["sl"], p["id"]))

    def _bron_sluit(self, p) -> bool:
        if p["bron"] == "WT":
            return bool(self._k1("SELECT 1 FROM wt_obs WHERE sig=? AND exit_utc IS NOT NULL", (p["ref"],)))
        if p["bron"] == "GB":
            return p["id"] in (self.db.get("k4_gb_sluit") or [])
        if p["bron"].startswith("ARENA"):
            return False
        return bool(self._k1("SELECT 1 FROM signals WHERE action='CLOSE' AND id>? AND outcome LIKE 'CLOSE FILLED%' AND json_extract(meta,'$.leg')=?",
                             (int(p["ref"]), p["bron"])))

    def _sluit(self, p, wanneer, px, reden) -> None:
        r, usd = self._netto(p, px, wanneer)
        self.db._x("UPDATE k4_trades SET sluit_utc=?, sluit_px=?, reden=?, r=?, usd=?, laatste=? WHERE id=?",
                   (iso(wanneer), round(px, 2), reden, round(r, 4), round(usd, 2) if p["echt"] else None, iso(wanneer), p["id"]))
        if p["echt"]:                                          # zelfde tabel als kantoor 1, zodat de doelmeter hem leest
            self.db._x("INSERT OR REPLACE INTO trades VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (p["id"], p["kant"], p["lots"], p["open_px"], round(px, 2), round(usd, 2), 0.0, 0.0, iso(wanneer), reden))
        staat = self.oordeel(p["bron"], p["kant"])[0]
        sl = f"k4_staat_{p['bron']}_{p['kant']}"
        if self.db.get(sl, "PROEF") != staat:
            self.db.set(sl, staat)
            self.db.event("INFO", "K4_LEERT", f"{p['bron']} {p['kant']} → {staat}")
            self._zend(f"🧠 Geleerd: {p['bron']} {p['kant']} staat nu op {staat}.")

    # ------------------------------------------------------------ nieuwe signalen
    def _bronnen(self, now, broker, tick) -> None:
        for i, ts, act, ref, sl, tp, meta, uit in self._k1(
                "SELECT id, ts_utc, action, entry_ref, sl, tp, meta, outcome FROM signals WHERE id>? ORDER BY id",
                (self.db.get("k4_signaal", 0),), alles=True):
            self.db.set("k4_signaal", i)
            leg = (json.loads(meta or "{}") or {}).get("leg")
            if act not in ("BUY", "SELL") or not str(uit).startswith("UITGEVOERD") or not (leg and ref and sl):
                continue
            if now - parse_iso(ts) <= VERS:
                self._instap(now, tick, leg, act, str(i), abs(ref - sl), abs(tp - ref) if tp else None, MAX_DUUR)
        for i, sp, side, t0, px, sl, tp in self._k1(
                "SELECT id, speler, side, open_utc, open_px, sl, tp FROM arena_trades WHERE id>? AND vooruit=1 ORDER BY id",
                (self.db.get("k4_arena", 0),), alles=True):
            self.db.set("k4_arena", i)
            if now - parse_iso(t0) <= VERS:
                regel = json.loads(self._k1("SELECT regel FROM arena_spelers WHERE id=?", (sp,), vast="{}"))
                self._instap(now, tick, f"ARENA-{sp}", side, str(i), abs(px - sl), abs(tp - px) if tp else None,
                             timedelta(minutes=regel.get("max_min") or 240))
        gezien = self.db.get("k4_wt") or []
        for sig, t0, ask, r in self._k1("SELECT sig, entry_utc, ask, r FROM wt_obs WHERE exit_utc IS NULL", alles=True):
            if sig not in gezien:
                gezien.append(sig)
                self.db.set("k4_wt", gezien[-50:])
                if now - parse_iso(t0) <= VERS:
                    self._instap(now, tick, "WT", "BUY", sig, r, 5 * r, timedelta(days=40))
        self._grotebar(now, broker, tick)

    def _grotebar(self, now, broker, tick) -> None:
        srv = self._srv(now)
        blok = srv.replace(hour=srv.hour // 4 * 4, minute=0, second=0, microsecond=0)
        if self.db.get("k4_h4") == blok.isoformat():
            return
        h4 = broker.candles("H4", 60)
        if len(h4) < 45 or self._srv(h4[-1].open_utc) != blok:        # nieuwe H4-candle nog niet begonnen
            return
        self.db.set("k4_h4", blok.isoformat())
        gb = [p for p in self._open() if p["bron"] == "GB"]
        for p in gb:
            n = sum(c.open_utc > parse_iso(p["open_utc"]) for c in h4)
            if n >= GB_BARS or h4[-2].close < min(c.low for c in h4[-2 - GB_LAAG:-2]):
                self.db.set("k4_gb_sluit", ((self.db.get("k4_gb_sluit") or []) + [p["id"]])[-20:])
        sinds = (srv - blok).total_seconds() / 60 - (60 if blok.hour == 0 else 0)
        if gb or not 0 <= sinds < 15:
            return
        s = grotebar_signaal([{"time": c.open_utc, "open": c.open, "high": c.high, "low": c.low, "close": c.close} for c in h4], GB)
        if s:
            self._instap(now, tick, "GB", "BUY", blok.isoformat(), s["sl_afstand"], s["tp_afstand"], MAX_DUUR)

    def _instap(self, now, tick, bron, kant, ref, dist, doel, duur) -> None:
        if dist < 0.5 or any(p["bron"] == bron and p["kant"] == kant for p in self._open()):
            return
        px = tick.ask if kant == "BUY" else tick.bid
        t = 1 if kant == "BUY" else -1
        lots, waarom = self._mag(now, bron, kant, dist, px)
        self.db._x("INSERT INTO k4_trades(bron,kant,ref,echt,waarom,open_utc,open_px,dist,sl,tp,lots,tot_utc,laatste) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (bron, kant, ref, int(lots > 0), waarom, iso(now), px, dist, px - t * dist, px + t * doel if doel else None,
                    lots, iso(now + duur), iso(now.replace(second=0, microsecond=0))))

    def _mag(self, now, bron, kant, dist, px) -> tuple[float, str]:
        if self.oordeel(bron, kant)[0] == "PAUZE":
            return 0.0, "bron op pauze"
        rem = self.rem(now)
        if rem:
            return 0.0, rem
        o = self._open(echt=True)
        if len(o) >= MAX_POS:
            return 0.0, "max posities"
        if sum(p["kant"] == kant for p in o) >= MAX_KANT:
            return 0.0, "max zelfde kant"
        eq = self.equity(now)
        ruimte = MAX_WAARDE * eq - sum(p["lots"] * 100 * p["open_px"] for p in o)
        lots = math.floor(min(eq * RISICO_PCT / 100 / (dist * 100), ruimte / (px * 100)) * 100 + 1e-9) / 100
        return (lots, "") if lots >= 0.01 else (0.0, "te klein")

    def rem(self, now) -> str:
        eq, d, s = self.equity(now), self.db.get("k4_dag") or {}, self.doel._s()
        if s.get("basis") and min(s["laagste"], eq) <= s["basis"] * (1 - PERIODEREM_PCT / 100):
            return "perioderem 10%"
        if d.get("dag") == self._srv(now).date().isoformat() and eq <= d["start"] * (1 - DAGREM_PCT / 100):
            return "dagrem 3%"
        return ""

    # ------------------------------------------------------------ berichten
    def _zend(self, t) -> None:
        self.tg.send("CLAUDE GOLD BOT · 🏢 KANTOOR 4 (papier)\n\n" + t)

    def report(self, now) -> str:
        eq, o = self.equity(now), self._open(echt=True)
        L = [self.doel.report(now, SimpleNamespace(balance=self.saldo(), equity=eq)), "",
             f"Kas ${eq:,.0f} · {len(o)} open · 1% risico per trade" + (f" · ⛔ {self.rem(now)}" if self.rem(now) else "")]
        L += [f"• {p['bron']} {p['kant']} {p['lots']:.2f} @ {p['open_px']:.2f} · stop {p['sl']:.2f}" for p in o]
        b = self.db.conn.execute("SELECT DISTINCT bron, kant FROM k4_trades ORDER BY bron, kant").fetchall()
        if b:
            L += ["", "🧠 Wat hij leert (R per trade, na kosten):"]
            for bron, kant in b[:20]:
                st, n, g = self.oordeel(bron, kant)
                L.append(f"• {bron} {kant}: {st} · {n} klaar" + (f" · gem {g:+.2f}R" if n else ""))
        return "\n".join(L)
