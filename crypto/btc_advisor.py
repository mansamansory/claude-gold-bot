"""BTC-EUR — ALLEEN-LEZEN adviesmodel met informatieve Telegram-meldingen. GEEN broker, GEEN orders.

Opdracht eigenaar 29-11-2026: "voor de bitcoin euro alleen een read only model met informatieve signaal-
meldingen naar de Telegram bot" (BUY / SELL / HOLD, met stop-loss en take-profit).
Data: openbare Bitvavo-candles (crypto/bitvavo.py). Regels liggen VAST (niet tunen op resultaten):

  Trend (dagcandles):  STIJGEND  als slot > EMA200 én EMA50 > EMA200
                       DALEND    als slot < EMA200 én EMA50 < EMA200
                       anders NEUTRAAL
  Signaal (op elke afgesloten 4-uurscandle):
     BUY   trend STIJGEND en RSI(14) 4u kruist omhoog door 40   (terugval in stijgende trend is voorbij)
     SELL  trend DALEND   en RSI(14) 4u kruist omlaag door 60   (opleving in dalende trend is voorbij)
     HOLD  in alle andere gevallen
  Stop-loss:  BUY  → laagste low van de laatste 10 4u-candles − 0,5 × ATR(14); SELL gespiegeld.
              Afstand altijd tussen 1 en 3 × ATR (te krap of te ruim wordt begrensd).
  Take-profit: TP1 = 1,5 × risico (R), TP2 = 3 × R vanaf de instapprijs (slot van de signaalcandle).
  Steun / weerstand ter info: laagste low en hoogste high van de laatste 20 4u-candles.

Bijhouden (hypothetisch, voor eerlijkheid): elk BUY/SELL-signaal wordt gevolgd tot stop-loss (−1 R),
TP2 (+3 R) of na 30 candles (5 dagen) tegen de slotkoers. Raken SL en TP2 in dezelfde candle → SL (voorzichtig).
Kosten-aanname 0,25% per kant (niet geverifieerd) wordt van het resultaat afgetrokken.
Dit is GEEN financieel advies en het model is ONBEWEZEN tot de historische en live-meting iets aantonen.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from core.timeutil import fmt_nl, iso, parse_iso, utc_now
from strategy.indicators import atr, ema, rsi

log = logging.getLogger("cgb.btc")

H4 = timedelta(hours=4)
FEE = 0.0025
MAX_BARS = 30
SCHEMA = """CREATE TABLE IF NOT EXISTS btc_signals (id INTEGER PRIMARY KEY AUTOINCREMENT, bar_utc TEXT UNIQUE,
 side TEXT, entry REAL, sl REAL, tp1 REAL, tp2 REAL, risk REAL, trend TEXT, reason TEXT,
 exit_utc TEXT, exit_price REAL, outcome TEXT, result_r REAL, tp1_hit INTEGER DEFAULT 0)"""


@dataclass
class Bar:
    t: datetime   # opening (UTC)
    o: float
    h: float
    l: float
    c: float


@dataclass
class Analysis:
    bar_utc: datetime | None = None
    price: float | None = None
    trend: str = "ONBEKEND"
    rsi: float | None = None
    atr: float | None = None
    action: str = "HOLD"
    reason: str = ""
    sl: float | None = None
    tp1: float | None = None
    tp2: float | None = None
    support: float | None = None
    resistance: float | None = None
    ema50_d: float | None = None
    ema200_d: float | None = None


def to_bars(rows) -> list[Bar]:
    return [Bar(datetime.fromtimestamp(r[0] / 1000, timezone.utc), r[1], r[2], r[3], r[4]) for r in rows]


def closed(bars: list[Bar], span: timedelta, now: datetime) -> list[Bar]:
    return [b for b in bars if b.t + span <= now]


def trend_of(daily: list[Bar]) -> tuple[str, float | None, float | None]:
    cl = [b.c for b in daily]
    e50, e200 = ema(cl, 50), ema(cl, 200)
    if not cl or e200[-1] is None or e50[-1] is None:
        return "ONBEKEND", e50[-1] if cl else None, None
    if cl[-1] > e200[-1] and e50[-1] > e200[-1]:
        return "STIJGEND", e50[-1], e200[-1]
    if cl[-1] < e200[-1] and e50[-1] < e200[-1]:
        return "DALEND", e50[-1], e200[-1]
    return "NEUTRAAL", e50[-1], e200[-1]


def analyze(h4: list[Bar], daily: list[Bar]) -> Analysis:
    a = Analysis()
    if len(h4) < 30:
        a.reason = "te weinig 4-uursdata"
        return a
    a.trend, a.ema50_d, a.ema200_d = trend_of(daily)
    cl = [b.c for b in h4]
    r = rsi(cl, 14)
    x = atr([b.h for b in h4], [b.l for b in h4], cl, 14)
    last = h4[-1]
    a.bar_utc, a.price, a.rsi, a.atr = last.t, last.c, r[-1], x[-1]
    a.support = min(b.l for b in h4[-20:])
    a.resistance = max(b.h for b in h4[-20:])
    if r[-1] is None or r[-2] is None or x[-1] is None:
        a.reason = "indicatoren nog niet opgewarmd"
        return a
    up = r[-2] < 40 <= r[-1]
    down = r[-2] > 60 >= r[-1]
    if a.trend == "STIJGEND" and up:
        a.action, a.reason = "BUY", "terugval in stijgende trend voorbij (RSI 4u weer boven 40)"
        raw = a.price - (min(b.l for b in h4[-10:]) - 0.5 * a.atr)
        risk = min(max(raw, a.atr), 3 * a.atr)
        a.sl, a.tp1, a.tp2 = a.price - risk, a.price + 1.5 * risk, a.price + 3 * risk
    elif a.trend == "DALEND" and down:
        a.action, a.reason = "SELL", "opleving in dalende trend voorbij (RSI 4u weer onder 60)"
        raw = (max(b.h for b in h4[-10:]) + 0.5 * a.atr) - a.price
        risk = min(max(raw, a.atr), 3 * a.atr)
        a.sl, a.tp1, a.tp2 = a.price + risk, a.price - 1.5 * risk, a.price - 3 * risk
    else:
        a.reason = {"STIJGEND": "stijgende trend, geen nieuw instapmoment",
                    "DALEND": "dalende trend, geen nieuw instapmoment",
                    "NEUTRAAL": "geen duidelijke trend — afwachten"}.get(a.trend, "trend onbekend")
    return a


def evaluate(side: str, entry: float, sl: float, tp1: float, tp2: float, after: list[Bar]):
    """Volgt een signaal over de candles erna. Geeft (outcome, exit_bar, exit_price, tp1_hit) of None als het loopt."""
    tp1_hit = False
    for i, b in enumerate(after):
        if side == "BUY":
            hit_sl, hit_tp2, hit_tp1 = b.l <= sl, b.h >= tp2, b.h >= tp1
        else:
            hit_sl, hit_tp2, hit_tp1 = b.h >= sl, b.l <= tp2, b.l <= tp1
        if hit_sl:
            return "STOP-LOSS", b, sl, tp1_hit
        if hit_tp2:
            return "TP2", b, tp2, True
        tp1_hit = tp1_hit or hit_tp1
        if i + 1 >= MAX_BARS:
            return "TIJD (5 dagen)", b, b.c, tp1_hit
    return None


def result_r(side: str, entry: float, exit_price: float, risk: float) -> float:
    move = (exit_price - entry) if side == "BUY" else (entry - exit_price)
    return (move - FEE * (entry + exit_price)) / risk


def eur(x: float | None) -> str:
    return "–" if x is None else f"{x:,.0f} €".replace(",", ".")


# ---------------------------------------------------------------------- achtergrondophaler
@dataclass
class Snapshot:
    h4: list[Bar] = field(default_factory=list)
    d1: list[Bar] = field(default_factory=list)
    updated_utc: datetime | None = None
    error: str | None = None


class BtcFeed:
    """Haalt elke paar minuten openbare candles op in een eigen thread (blokkeert de bot nooit)."""

    def __init__(self, market="BTC-EUR", refresh_s=300, fetcher=None):
        from crypto.bitvavo import fetch
        self.market, self.refresh_s = market, refresh_s
        self._fetch = fetcher or fetch
        self._lock = threading.Lock()
        self._snap = Snapshot()
        self._stop = threading.Event()

    def refresh(self) -> Snapshot:
        s = Snapshot()
        try:
            s.h4 = to_bars(self._fetch(self.market, "4h", None, 300))
            s.d1 = to_bars(self._fetch(self.market, "1d", None, 260))
            s.updated_utc = utc_now()
        except Exception as e:
            s.error = repr(e)
            log.warning("BTC-feed fout: %s", e)
        with self._lock:
            if s.updated_utc or not self._snap.updated_utc:
                self._snap = s
            else:
                self._snap.error = s.error
        return s

    def snapshot(self) -> Snapshot:
        with self._lock:
            return self._snap

    def _loop(self):
        while not self._stop.is_set():
            self.refresh()
            self._stop.wait(self.refresh_s)

    def start(self):
        threading.Thread(target=self._loop, name="btc", daemon=True).start()

    def stop(self):
        self._stop.set()


# ---------------------------------------------------------------------- verwerking in de hoofdthread
class BtcAdvisor:
    def __init__(self, db, tg, feed, market="BTC-EUR", daily_nl="08:00"):
        self.db, self.tg, self.feed, self.market, self.daily_nl = db, tg, feed, market, daily_nl
        db.conn.execute(SCHEMA)
        db.conn.commit()
        self._seen_bar = None

    # opslag
    def _open(self):
        return self.db.conn.execute("SELECT id, bar_utc, side, entry, sl, tp1, tp2, risk, tp1_hit FROM btc_signals "
                                    "WHERE outcome IS NULL ORDER BY id DESC LIMIT 1").fetchone()

    def results(self) -> list[float]:
        return [r[0] for r in self.db.conn.execute("SELECT result_r FROM btc_signals WHERE result_r IS NOT NULL")]

    def track_line(self) -> str:
        rs = self.results()
        if not rs:
            return "Trackrecord model: nog geen afgeronde signalen."
        wins = sum(r > 0 for r in rs)
        return (f"Trackrecord model: {len(rs)} signalen | {wins} winst | gem {sum(rs) / len(rs):+.2f} R | "
                f"totaal {sum(rs):+.1f} R")

    def step(self, now) -> None:
        snap = self.feed.snapshot()
        if not snap.updated_utc:
            return
        h4 = closed(snap.h4, H4, now)
        d1 = closed(snap.d1, timedelta(days=1), now)
        if not h4:
            return
        self._follow(h4)
        last = h4[-1].t
        if self._seen_bar != last:
            self._seen_bar = last
            a = analyze(h4, d1)
            if a.action in ("BUY", "SELL"):
                self._new_signal(a)
        from core.timeutil import to_nl
        nl = to_nl(now)
        key = f"btc_daily_{nl.date()}"
        if nl.strftime("%H:%M") >= self.daily_nl and not self.db.get(key):
            self.db.set(key, True)
            self.tg.send(self.report(now, header="☀️ BTC-EUR DAGOVERZICHT"))

    def _new_signal(self, a: Analysis) -> None:
        if self._open():
            self.db.event("INFO", "BTC_SIGNAL_SKIP", f"{a.action} {iso(a.bar_utc)}: vorig signaal loopt nog")
            return
        risk = abs(a.price - a.sl)
        try:
            self.db._x("INSERT INTO btc_signals(bar_utc,side,entry,sl,tp1,tp2,risk,trend,reason) VALUES(?,?,?,?,?,?,?,?,?)",
                       (iso(a.bar_utc), a.action, a.price, a.sl, a.tp1, a.tp2, risk, a.trend, a.reason))
        except Exception:
            return  # al geregistreerd (herstart)
        self.db.event("INFO", "BTC_SIGNAL", f"{a.action} {a.price:.0f} sl {a.sl:.0f} tp2 {a.tp2:.0f}")
        self.tg.send(self.signal_msg(a))

    def _follow(self, h4: list[Bar]) -> None:
        row = self._open()
        if not row:
            return
        sid, bar_utc, side, entry, sl, tp1, tp2, risk, tp1_hit = row
        start = parse_iso(bar_utc)
        after = [b for b in h4 if b.t > start]
        res = evaluate(side, entry, sl, tp1, tp2, after)
        if res is None:
            hit = any((b.h >= tp1) if side == "BUY" else (b.l <= tp1) for b in after)
            if hit and not tp1_hit:
                self.db._x("UPDATE btc_signals SET tp1_hit=1 WHERE id=?", (sid,))
                self.tg.send(f"CLAUDE GOLD BOT\n\n₿ BTC-EUR: TP1 ({eur(tp1)}) bereikt voor het {side}-signaal. "
                             "Informatief: veel handelaren nemen hier deels winst of zetten de stop op instap.")
            return
        outcome, b, px, t1 = res
        r = result_r(side, entry, px, risk)
        self.db._x("UPDATE btc_signals SET exit_utc=?, exit_price=?, outcome=?, result_r=?, tp1_hit=? WHERE id=?",
                   (iso(b.t + H4), px, outcome, r, int(t1 or tp1_hit), sid))
        self.tg.send(f"CLAUDE GOLD BOT\n\n₿ BTC-EUR signaal afgesloten (hypothetisch)\n{side} {eur(entry)} → {eur(px)} "
                     f"({outcome}) = {r:+.2f} R na kosten-aanname\n{self.track_line()}")

    # teksten
    def signal_msg(self, a: Analysis) -> str:
        nl_side = {"BUY": "KOPEN (BUY)", "SELL": "VERKOPEN / NIET KOPEN (SELL)"}[a.action]
        extra = ("\nZonder short-mogelijkheid betekent SELL: niet instappen of winst nemen op een bestaande positie."
                 if a.action == "SELL" else "")
        return ("CLAUDE GOLD BOT\n\n₿ BTC-EUR — INFORMATIEF SIGNAAL\n(ONBEWEZEN model · geen financieel advies · geen order)\n\n"
                f"Actie: {nl_side}\nPrijs: ± {eur(a.price)} (slot 4u-candle {fmt_nl(a.bar_utc + H4)})\n"
                f"Stop-loss: {eur(a.sl)}\nTake-profit 1: {eur(a.tp1)} (1,5R)\nTake-profit 2: {eur(a.tp2)} (3R)\n"
                f"Trend (dag): {a.trend} | RSI 4u: {a.rsi:.0f}\nSteun: {eur(a.support)} | weerstand: {eur(a.resistance)}\n"
                f"Reden: {a.reason}{extra}\n\n{self.track_line()}")

    def report(self, now, header="₿ BTC-EUR ANALYSE") -> str:
        snap = self.feed.snapshot()
        if not snap.updated_utc:
            return f"CLAUDE GOLD BOT\n\n{header}\nNog geen koersdata (Bitvavo) ontvangen. {snap.error or ''}".strip()
        h4, d1 = closed(snap.h4, H4, now), closed(snap.d1, timedelta(days=1), now)
        a = analyze(h4, d1)
        row = self._open()
        lines = [f"CLAUDE GOLD BOT\n\n{header}\n(informatief · ONBEWEZEN · geen advies)",
                 f"Prijs: ± {eur(a.price)} | trend (dag): {a.trend}",
                 f"RSI 4u: {a.rsi:.0f}" if a.rsi is not None else "RSI 4u: –",
                 f"Steun: {eur(a.support)} | weerstand: {eur(a.resistance)}"]
        if row:
            _, bar_utc, side, entry, sl, tp1, tp2, risk, tp1_hit = row
            lines.append(f"Lopend signaal: {side} vanaf {eur(entry)} | SL {eur(sl)} | TP1 {eur(tp1)}"
                         f"{' (bereikt)' if tp1_hit else ''} | TP2 {eur(tp2)}")
            lines.append("Advies nu: HOLD (signaal loopt)")
        else:
            lines.append(f"Advies nu: {a.action} — {a.reason}")
        lines.append(self.track_line())
        lines.append(f"Data: Bitvavo, bijgewerkt {fmt_nl(snap.updated_utc)}")
        return "\n".join(lines)
