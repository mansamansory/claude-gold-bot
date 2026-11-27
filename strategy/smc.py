"""SMC_SWEEP_CHOCH_V1 — Smart Money Concepts, objectief en zonder look-ahead.

Bouwstenen (definities zoals in de SMC/ICT-literatuur en de smartmoneyconcepts-bibliotheek):
* Swing high/low (fractal, lengte L): pas BEVESTIGD als er L afgeronde candles rechts van staan.
* Structuur (BOS/CHoCH): close boven laatste bevestigde swing high = bullish break; onder swing low = bearish.
* Liquidity sweep: candle prikt met de wick door een bevestigde swing low (high) maar sluit erboven (eronder).
* CHoCH na sweep: close voorbij de laatste bevestigde swing high (low) van vóór de sweep.
* Fair Value Gap (3 candles): bullish als low[j] > high[j-2]; zone = [high[j-2], low[j]].
* Order Block: laatste tegengestelde candle in de impuls (bullish OB = laatste bearish candle).
* Premium/discount: koop alleen in de onderste helft (discount) van de impuls; verkoop in de bovenste.
* Killzones (New Yorkse tijd, dus zomertijdbestendig): Londen 02:00–05:00 en New York 07:00–10:00.

Handelsregels (BUY; SELL gespiegeld):
1. M15-structuur bullish (laatste break omhoog).
2. M5: sweep van een swing low, binnen `choch_within` M5-candles gevolgd door een CHoCH omhoog.
3. Zone = meest recente bullish FVG in de impuls, anders de Order Block.
4. Binnen `setup_expiry` M5-candles: M1 raakt de zone, sluit in discount en boven de sweep-low → BUY.
5. SL = sweep-low − buffer; TP = entry + reward_risk × risico. Eén trade per setup, max per dag.
6. Open positie wordt om `flat_time_ny` gesloten (vóór de dagelijkse rollover/swap).

Dit is een HYPOTHESE. Pas na een eerlijke backtest (ontwikkeling → validatie → test) telt hij.
"""
from __future__ import annotations

from datetime import time as dtime

from core.models import BUY, CLOSE, HOLD, SELL, Candle, Signal
from core.timeutil import NY_TZ
from strategy.indicators import atr


def swings(c: list[Candle], L: int) -> list[tuple[int, str, float]]:
    """Bevestigde swings: (index, 'H'/'L', prijs). Index i is bevestigd bij i+L."""
    out = []
    for i in range(L, len(c) - L):
        h, lo = c[i].high, c[i].low
        if all(h > c[k].high for k in range(i - L, i)) and all(h >= c[k].high for k in range(i + 1, i + L + 1)):
            out.append((i, "H", h))
        if all(lo < c[k].low for k in range(i - L, i)) and all(lo <= c[k].low for k in range(i + 1, i + L + 1)):
            out.append((i, "L", lo))
    return out


def structure_bias(c: list[Candle], L: int) -> int:
    """+1 bullish / −1 bearish / 0 onbekend: richting van de laatste close-break van een
    swing die op dat moment al bevestigd was."""
    sw = swings(c, L)
    bias, last_h, last_l, k = 0, None, None, 0
    sw.sort(key=lambda s: s[0] + L)  # volgorde van bevestiging
    for j in range(len(c)):
        while k < len(sw) and sw[k][0] + L <= j:
            if sw[k][1] == "H":
                last_h = sw[k][2]
            else:
                last_l = sw[k][2]
            k += 1
        if last_h is not None and c[j].close > last_h:
            bias, last_h = 1, None
        elif last_l is not None and c[j].close < last_l:
            bias, last_l = -1, None
    return bias


def fvg(c: list[Candle], a: int, b: int, direction: int):
    """Meest recente FVG in c[a..b] in de gegeven richting → (onder, boven) of None."""
    for j in range(b, max(a + 2, 2) - 1, -1):
        if direction > 0 and c[j].low > c[j - 2].high:
            return (c[j - 2].high, c[j].low)
        if direction < 0 and c[j].high < c[j - 2].low:
            return (c[j].high, c[j - 2].low)
    return None


def order_block(c: list[Candle], a: int, b: int, direction: int):
    for j in range(b, a - 1, -1):
        if direction > 0 and c[j].close < c[j].open:
            return (c[j].low, c[j].high)
        if direction < 0 and c[j].close > c[j].open:
            return (c[j].low, c[j].high)
    return None


def in_killzone(t, zones) -> bool:
    ny = t.astimezone(NY_TZ).time()
    return any(dtime.fromisoformat(a) <= ny < dtime.fromisoformat(b) for a, b in zones)


class SmcStrategy:
    name = "SMC_SWEEP_CHOCH_V1"

    def __init__(self, cfg: dict):
        self.L5 = cfg.get("swing_len_m5", 3)
        self.L15 = cfg.get("swing_len_m15", 3)
        self.choch_within = cfg.get("choch_within", 12)
        self.expiry = cfg.get("setup_expiry", 24)
        self.rr = cfg.get("smc_reward_risk", 2.5)
        self.min_sl = cfg.get("min_sl_usd", 1.5)
        self.buffer_atr = cfg.get("sl_buffer_atr", 0.1)
        self.killzones = cfg.get("killzones_ny", [["02:00", "05:00"], ["07:00", "10:00"]])
        self.flat_time = dtime.fromisoformat(cfg.get("flat_time_ny", "15:55"))
        self.max_per_day = cfg.get("max_trades_per_day", 2)
        self.window5 = cfg.get("window_m5", 120)
        self.zone_mode = cfg.get("zone_mode", "fvg_or_ob")
        self._m5_key = self._m15_key = None
        self._bias = 0
        self._setup = None
        self._used: set = set()
        self._day, self._day_count = None, 0

    # ---------- analyse per nieuwe M5/M15-candle (gecachet) ----------
    def _update(self, m5: list[Candle], m15: list[Candle]) -> None:
        if m15 and m15[-1].open_utc != self._m15_key:
            self._m15_key = m15[-1].open_utc
            self._bias = structure_bias(m15[-200:], self.L15)
        if not m5 or m5[-1].open_utc == self._m5_key:
            return
        self._m5_key = m5[-1].open_utc
        c = m5[-self.window5:]
        n = len(c)
        sw = swings(c, self.L5)
        a5 = atr([x.high for x in c], [x.low for x in c], [x.close for x in c], 14)[-1] or 0.0
        best = None
        for k in range(max(0, n - self.expiry - self.choch_within), n):
            conf = [s for s in sw if s[0] + self.L5 < k]  # bevestigd vóór de sweep-candle
            lows = [s for s in conf if s[1] == "L"]
            highs = [s for s in conf if s[1] == "H"]
            for d in (1, -1):
                if d > 0 and lows and highs:
                    lvl = lows[-1][2]
                    if not (c[k].low < lvl < c[k].close):
                        continue
                    ch_lvl = highs[-1][2]
                elif d < 0 and lows and highs:
                    lvl = highs[-1][2]
                    if not (c[k].high > lvl > c[k].close):
                        continue
                    ch_lvl = lows[-1][2]
                else:
                    continue
                for e in range(k + 1, min(n, k + 1 + self.choch_within)):
                    if (d > 0 and c[e].close > ch_lvl) or (d < 0 and c[e].close < ch_lvl):
                        if n - 1 - e > self.expiry:
                            break
                        ext = min(x.low for x in c[k:e + 1]) if d > 0 else max(x.high for x in c[k:e + 1])
                        far = max(x.high for x in c[k:e + 1]) if d > 0 else min(x.low for x in c[k:e + 1])
                        if any((d > 0 and x.low < ext) or (d < 0 and x.high > ext) for x in c[e + 1:]):
                            break  # sweep-extreem na CHoCH doorbroken = setup ongeldig
                        zone = fvg(c, k, e, d)
                        if zone is None and self.zone_mode == "fvg_or_ob":
                            zone = order_block(c, max(0, k - 3), e, d)
                        if zone:
                            best = dict(dir=d, zone=zone, ext=ext, far=far, key=c[e].open_utc,
                                        buffer=self.buffer_atr * a5)
                        break
        self._setup = best

    # ---------- beslissing per afgeronde M1-candle ----------
    def evaluate(self, m1: list[Candle], m5: list[Candle], m15: list[Candle],
                 position_side: str | None = None) -> Signal:
        if len(m1) < 2 or len(m5) < 30 or len(m15) < 30:
            return Signal(HOLD, "Onvoldoende historische candles")
        bar = m1[-1]
        t_close = bar.open_utc.astimezone(NY_TZ)
        if position_side is not None:
            if t_close.time() >= self.flat_time:
                return Signal(CLOSE, "Vlak vóór New York-close (geen swap/rollover)", bar.open_utc)
            return Signal(HOLD, "Positie open", bar.open_utc)
        self._update(m5, m15)
        day = t_close.date()
        if day != self._day:
            self._day, self._day_count = day, 0
        s = self._setup
        if not s or s["key"] in self._used or self._day_count >= self.max_per_day:
            return Signal(HOLD, "Geen actieve SMC-setup", bar.open_utc)
        if not in_killzone(bar.open_utc, self.killzones):
            return Signal(HOLD, "Buiten killzone", bar.open_utc)
        d = s["dir"]
        if self._bias != d:
            return Signal(HOLD, "M15-structuur niet in lijn", bar.open_utc)
        lo, hi = s["zone"]
        mid = (s["ext"] + s["far"]) / 2
        e = bar.close
        if d > 0:
            touched = bar.low <= hi and e >= lo
            ok = touched and e <= mid and e > s["ext"]
            sl = s["ext"] - s["buffer"]
        else:
            touched = bar.high >= lo and e <= hi
            ok = touched and e >= mid and e < s["ext"]
            sl = s["ext"] + s["buffer"]
        if not ok:
            return Signal(HOLD, "Wacht op retrace in zone (discount/premium)", bar.open_utc)
        risk = abs(e - sl)
        if risk < self.min_sl:
            return Signal(HOLD, "Stop te krap t.o.v. kosten", bar.open_utc)
        self._used.add(s["key"])
        self._day_count += 1
        tp = e + self.rr * risk if d > 0 else e - self.rr * risk
        meta = {"zone": [round(lo, 2), round(hi, 2)], "sweep": round(s["ext"], 2), "bias_m15": self._bias}
        return Signal(BUY if d > 0 else SELL,
                      "Liquidity sweep + CHoCH, retrace in " + ("FVG/OB" ), bar.open_utc, e, sl, tp, meta)
