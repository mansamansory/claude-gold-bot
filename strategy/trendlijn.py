"""TL — trendlijn-koop "TL-koop v2" (methode eigenaar, uitgebouwd in ronde 32; opdracht eigenaar 19-12-2026: een APARTE
tactiek naast alle bestaande poten). Status: ONBEWEZEN — alleen demo, meten.

Regels (exact zoals getoetst: research/ronde32_methode_uitbouw.py, variant I=1 SL=1 M=0 F=0):
- H1, alleen GESLOTEN candles. Swingpunt = unieke hoogste/laagste in ±3 candles (bekend 3 candles later).
- Setup: laatste twee bevestigde bodems L1 < L2 en de laatste top boven L2. Trendlijn door L1 en L2.
  Supportgebied = L2 + 25% van (top − L2).
- Signaalcandle: low raakt het supportgebied of de lijn, slot boven de lijn én boven L2, en AFWIJZING: slot in het
  bovenste derde én onderlont ≥ 40% van de candle. Sluit een candle onder L2, dan vervalt de setup.
- Instap: KOOPSTOP op high signaalcandle + 0,1×ATR14(H1); 3 uur geldig (de 3 H1-candles na het signaal).
- Stop: laagste van (low signaalcandle, trendlijn) − 0,1×ATR. Doel: 3× het risico vanaf de werkelijke instap.
- Uit na 48 uur als stop/doel niet geraakt is. Eén positie tegelijk; één trade per setup (bodem L2).
- Alleen kopen. Risico per trade via de gewone risicoregels (0,5%).
"""
from __future__ import annotations

from datetime import datetime, timedelta

import math

from core.models import BUY, CLOSE, HOLD, Signal

LEG = "TL"
K = 3
RR = 3.0
MAX_BARS = 48          # instapcandle + 47 → 48 uur
TRIG_BARS = 3
NAAM = "TL · trendlijn-koop v2 (ONBEWEZEN)"


def _atr(h, l, c, n=14):
    out = [math.nan] * len(c)
    tr = []
    for i in range(len(c)):
        pc = c[i - 1] if i else c[0]
        tr.append(max(h[i] - l[i], abs(h[i] - pc), abs(l[i] - pc)))
        if i >= n - 1:
            out[i] = sum(tr[i - n + 1:i + 1]) / n
    return out


def scan(o, h, l, c):
    """Herhaal de backtest over de gegeven (gesloten) H1-candles.
    Geeft (trades, wachtend): trades = [dict(e, px, stop, tgt, uit, ex)] (uit/ex None = nog open);
    wachtend = [dict(j, trig, stop, p2)] = signalen waarvan het koopstop-venster nog niet om is en die nog niet gevuld zijn."""
    n = len(c)
    atr = _atr(h, l, c)
    ph, pl = [False] * n, [False] * n
    for i in range(K, n - K):
        wh, wl = h[i - K:i + K + 1], l[i - K:i + K + 1]
        ph[i] = h[i] == max(wh) and wh.count(h[i]) == 1
        pl[i] = l[i] == min(wl) and wl.count(l[i]) == 1
    trades, wachtend, lows, tops, setup, used, free = [], [], [], [], None, set(), 0
    for j in range(K, n):
        p = j - K
        if pl[p]:
            lows.append((p, l[p]))
        if ph[p]:
            tops.append((p, h[p]))
        if len(lows) >= 2 and tops and (setup is None or setup[2] != lows[-1][0]):
            (p1, v1), (p2, v2) = lows[-2], lows[-1]
            setup = (p1, v1, p2, v2) if (v2 > v1 and tops[-1][1] > v2) else None
        if setup is None or j < free or setup[2] in used or not math.isfinite(atr[j]):
            continue
        p1, v1, p2, v2 = setup
        if j <= p2 + K:
            continue
        line = v1 + (v2 - v1) * (j - p1) / (p2 - p1)
        zone = v2 + 0.25 * (tops[-1][1] - v2)
        if c[j] < v2:
            used.add(p2)
            continue
        if not (l[j] <= max(zone, line) and c[j] > line and c[j] > v2):
            continue
        rng = max(h[j] - l[j], 1e-12)
        if not ((c[j] - l[j]) / rng >= 2 / 3 and (min(o[j], c[j]) - l[j]) / rng >= 0.4):
            continue
        a = atr[j]
        stop = min(l[j], line) - 0.1 * a
        trig = h[j] + 0.1 * a
        e = None
        for k in range(j + 1, min(j + 1 + TRIG_BARS, n)):
            if h[k] >= trig:
                e, px = k, max(trig, o[k])
                break
        if e is None:
            if j + TRIG_BARS >= n:                       # venster loopt nog (live)
                wachtend.append({"j": j, "trig": trig, "stop": stop, "p2": p2})
            continue
        risk = px - stop
        if risk <= 0:
            continue
        used.add(p2)
        tgt, ex, last = px + RR * risk, None, min(e + MAX_BARS - 1, n - 1)
        k = e
        for k in range(e, last + 1):
            if l[k] <= stop:
                ex = stop
                break
            if h[k] >= tgt:
                ex = tgt
                break
        if ex is None and e + MAX_BARS - 1 > n - 1:      # nog open aan het eind van de data
            trades.append({"e": e, "px": px, "stop": stop, "tgt": tgt, "uit": None, "ex": None})
            free = n
            continue
        ex = c[last] if ex is None else ex
        trades.append({"e": e, "px": px, "stop": stop, "tgt": tgt, "uit": k, "ex": ex})
        free = k + 1
    return trades, wachtend


class TrendlijnLeg:
    leg = LEG

    def __init__(self, cfg: dict | None = None, db=None):
        self.cfg = cfg or {}
        self.db = db
        self._last_h1 = None
        self.pending: list[dict] = []     # {trig, stop, p2_utc, tot_utc}
        self._fired: set = set()
        self._last = None

    def _refresh(self, h1, now: datetime) -> None:
        bars = [b for b in (h1 or []) if b.open_utc + timedelta(hours=1) <= now]
        if not bars or bars[-1].open_utc == self._last_h1:
            return
        self._last_h1 = bars[-1].open_utc
        o = [b.open for b in bars]
        h = [b.high for b in bars]
        l = [b.low for b in bars]
        c = [b.close for b in bars]
        _, w = scan(o, h, l, c)
        self.pending = [{"trig": x["trig"], "stop": x["stop"], "p2_utc": bars[x["p2"]].open_utc,
                         "sig_utc": bars[x["j"]].open_utc,
                         "tot_utc": bars[x["j"]].open_utc + timedelta(hours=1 + TRIG_BARS)}
                        for x in w if bars[x["p2"]].open_utc not in self._fired]
        if self.db is not None:
            try:
                self.db.set("tl_wachtend", [{"koopstop": round(x["trig"], 2), "stop": round(x["stop"], 2),
                                              "geldig_tot": x["tot_utc"].isoformat()} for x in self.pending])
            except Exception:
                pass

    def release(self, sig) -> None:
        x, self._last = self._last, None
        if x and (sig.meta or {}).get("leg") == LEG:
            self._fired.discard(x["p2_utc"])
            if x not in self.pending:
                self.pending.append(x)

    def evaluate(self, m1, h1, position=None) -> Signal:
        meta = {"leg": LEG}
        if not m1:
            return Signal(HOLD, "Geen candles", meta=meta)
        bar = m1[-1]
        now = bar.open_utc + timedelta(minutes=1)
        if position is not None:
            if position.open_utc and now >= position.open_utc + timedelta(hours=MAX_BARS):
                return Signal(CLOSE, "TL: 48 uur verstreken zonder stop/doel", bar.open_utc, meta=meta)
            return Signal(HOLD, "TL-positie open", bar.open_utc, meta=meta)
        self._refresh(h1, now)
        live = [x for x in self.pending if x["sig_utc"] + timedelta(hours=1) <= bar.open_utc and now <= x["tot_utc"]]
        self.pending = [x for x in self.pending if now <= x["tot_utc"]]
        hit = sorted((x for x in live if bar.high >= x["trig"]), key=lambda x: x["sig_utc"])
        if not hit:
            if live:
                x = live[0]
                return Signal(HOLD, f"TL: koopstop {x['trig']:.2f} wacht (stop {x['stop']:.2f}, geldig tot "
                                    f"{x['tot_utc']:%H:%M} UTC)", bar.open_utc, meta=meta)
            return Signal(HOLD, "TL: geen setup", bar.open_utc, meta=meta)
        x = hit[0]
        self.pending.remove(x)
        self._fired.add(x["p2_utc"])
        self._last = x
        e = max(bar.close, x["trig"])
        if e <= x["stop"]:
            return Signal(HOLD, "TL: koers onder de stop, geen instap", bar.open_utc, meta=meta)
        tp = e + RR * (e - x["stop"])
        reason = (f"TL trendlijn-koop v2: koopstop {x['trig']:.2f} geraakt · stop {x['stop']:.2f} (onder candle/trendlijn) · "
                  f"doel 3R · uit na 48 u (ONBEWEZEN)")
        return Signal(BUY, reason, bar.open_utc, e, round(x["stop"], 2), round(tp, 2),
                      {"leg": LEG, "sl_vast": True, "rr": RR})
