"""Live koersstroom voor engine en AI (eigenaar 15-12-2026 20:37: 'engine, AI en dashboard scherp op de hoogte van
de actuele trend; candles per tick, nauwkeurig tot op de milliseconde').

- ingest(): ALLE ticks sinds de vorige keer (MT5 copy_ticks_from, tijdstempel in milliseconden), niet alleen de
  laatste koers per lusronde: zo wordt geen tick overgeslagen, ook al loopt de hoofdlus elke paar seconden.
- forming(tf): de LOPENDE candle (M1/M5/M15/H1) opgebouwd uit die ticks — ook het nog niet afgesloten uur.
- trend(): actuele richting over 1 min, 5 min, 15 min, 1 uur en 4 uur: koers nu vs. koers toen, afgezet tegen de
  normale beweging (ATR). Dit is een feitelijke 'wat doet de markt NU', geen voorspelling en geen bewezen voorsprong.
Alles in UTC (core/timeutil); NL-tijd alleen in de presentatie.
"""
from __future__ import annotations

import bisect
import math
from datetime import datetime, timedelta, timezone

TF_SEC = {"M1": 60, "M5": 300, "M15": 900, "H1": 3600}
HORIZONS = (("1m", 60), ("5m", 300), ("15m", 900), ("1u", 3600), ("4u", 14400))
KEEP_SEC = 4 * 3600 + 600


def _ms(dt: datetime) -> int:
    return int(round(dt.timestamp() * 1000))


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


class LiveFeed:
    def __init__(self):
        self._t: list[int] = []              # utc_ms, oplopend (parallelle lijsten: snel zoeken met bisect)
        self._b: list[float] = []
        self._a: list[float] = []
        self.last_src_msc = 0                # brontijd (server, ms) van de laatst verwerkte tick
        self.n_total = 0

    # ------------------------------------------------------------------ invoer
    def ingest(self, ticks) -> int:
        """ticks: lijst (utc_ms, bid, ask, src_msc). Dubbele/oudere worden overgeslagen."""
        n = 0
        for utc_ms, bid, ask, src in ticks:
            if src <= self.last_src_msc or not bid:
                continue
            if self._t and utc_ms < self._t[-1]:
                utc_ms = self._t[-1]
            self._t.append(int(utc_ms))
            self._b.append(float(bid))
            self._a.append(float(ask))
            self.last_src_msc = int(src)
            n += 1
        self.n_total += n
        if self._t and self._t[0] < self._t[-1] - (KEEP_SEC + 1800) * 1000:   # af en toe in één keer inkorten
            k = bisect.bisect_left(self._t, self._t[-1] - KEEP_SEC * 1000)
            del self._t[:k], self._b[:k], self._a[:k]
        return n

    def ingest_tick(self, tick) -> int:
        """Terugval als de broker geen tickgeschiedenis levert (simulator): alleen de laatste koers."""
        if tick is None or tick.time_utc is None:
            return 0
        return self.ingest([(_ms(tick.time_utc), tick.bid, tick.ask, int(tick.source_epoch_msc))])

    # ------------------------------------------------------------------ uitvoer
    def last(self):
        return (self._t[-1], self._b[-1], self._a[-1]) if self._t else None

    def forming(self, tf: str) -> dict | None:
        """Lopende candle (bid) van het huidige tf-blok, uit ticks."""
        if not self._t:
            return None
        step = TF_SEC[tf] * 1000
        now_ms = self._t[-1]
        start = now_ms - now_ms % step
        seg = self._b[bisect.bisect_left(self._t, start):]
        if not seg:
            return None
        return {"tf": tf, "start_utc": _dt(start).isoformat(timespec="seconds"), "open": seg[0], "high": max(seg),
                "low": min(seg), "close": seg[-1], "ticks": len(seg), "loopt_nog": True,
                "sec_verstreken": round((now_ms - start) / 1000, 1)}

    def _price_at(self, ms: int, m5=None) -> float | None:
        """Koers (bid) op tijdstip ms: uit ticks als die ver genoeg teruggaan, anders uit afgesloten M5-candles."""
        if self._t and self._t[0] <= ms:
            return self._b[max(bisect.bisect_right(self._t, ms) - 1, 0)]
        if m5:
            for c in reversed(m5):
                if _ms(c.open_utc) <= ms:
                    return c.close if _ms(c.open_utc) + 300_000 <= ms else c.open
        return None

    def trend(self, m5=None) -> dict:
        last = self.last()
        if not last:
            return {}
        now_ms, bid, ask = last
        atr = _atr_m5(m5)
        out = {"laatste_tick_utc": _dt(now_ms).isoformat(timespec="milliseconds"), "bid": bid, "ask": ask,
               "ticks_laatste_minuut": self.count_since(now_ms - 60_000), "horizon": {}}
        for name, sec in HORIZONS:
            ref = self._price_at(now_ms - sec * 1000, m5)
            if ref is None:
                continue
            ch = bid - ref
            d = {"verandering_usd": round(ch, 2), "pct": round(ch / ref * 100, 3)}
            if atr:
                norm = atr * math.sqrt(sec / 300.0)
                d["kracht"] = round(ch / norm, 2)          # verandering in 'normale beweging' voor deze horizon
                d["richting"] = "OP" if ch > 0.5 * norm else "NEER" if ch < -0.5 * norm else "VLAK"
            out["horizon"][name] = d
        h = out["horizon"]
        out["kort"] = _combine(h.get("5m"), h.get("15m"))
        out["middellang"] = _combine(h.get("1u"), h.get("4u"))
        return out

    def count_since(self, ms: int) -> int:
        return len(self._t) - bisect.bisect_left(self._t, ms)


def _combine(a, b) -> str:
    r = [x.get("richting") for x in (a, b) if x and x.get("richting")]
    if not r:
        return "ONBEKEND"
    if all(x == "OP" for x in r):
        return "OP"
    if all(x == "NEER" for x in r):
        return "NEER"
    if "OP" in r and "NEER" in r:
        return "WISSELEND"
    return "OP" if "OP" in r else "NEER" if "NEER" in r else "VLAK"


def _atr_m5(m5, n: int = 14) -> float | None:
    if not m5 or len(m5) < n + 1:
        return None
    tr = []
    for p, c in zip(m5[-n - 1:-1], m5[-n:]):
        tr.append(max(c.high - c.low, abs(c.high - p.close), abs(c.low - p.close)))
    return sum(tr) / len(tr) or None


def flip(prev: dict | None, cur: dict | None) -> str | None:
    """Nieuwe korte-termijn-richting (OP↔NEER, of uit VLAK naar OP/NEER)? Dan tekst voor de AI, anders None."""
    if not prev or not cur:
        return None
    a, b = prev.get("kort"), cur.get("kort")
    if b in ("OP", "NEER") and a != b and a != "ONBEKEND":
        return f"actuele trend (5-15 min) omgeslagen: {a} → {b}"
    return None
