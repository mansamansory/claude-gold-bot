"""Onderzoeksronde 3 (30-11-2026) — populaire "YouTube/TradingView"-goudstrategieën, VOORAF vastgelegd.

Bron van de ideeën: veelbesproken XAUUSD-dagstrategieën (TradingView-ideeën, MQL5-blogs, video-samenvattingen).
De regels hieronder zijn één vaste, eerlijke vertaling per idee; niets wordt achteraf bijgesteld.
Al eerder getest en hier NIET herhaald: Aziatische range-breakout (ASIAN_RANGE_BREAKOUT_V1), SMC sweep+CHoCH.

Data: XAUUSD M1 (Pepperstone, dec-2024 t/m nov-2026), tijden in New Yorkse tijd (servertijd = NY + 7 u).
Algemeen: instap op de OPEN van de candle na het signaal; stop en doel staan vast; raakt een candle stop én doel
→ stop (voorzichtig); maximaal 1 trade per dag per hypothese; uiterlijk uit om de genoemde eindtijd (slotkoers).
Kosten 0,32 USD/oz per trade (spread 0,20 + slippage 0,05 + commissie 0,07). Trades met risico < 1,00 USD/oz
worden overgeslagen (kosten zouden > 32% van R zijn). Resultaat in R = (winst − kosten) / risico.

 Y1 NY Opening Range Breakout: range = high/low van 09:30-09:59 NY (M1). Daarna de eerste M5-slot buiten de range
    (tot 11:30) → instap in die richting; stop = andere kant van de range; doel 2R; uit uiterlijk 16:00 NY.
 Y2 Londense sweep van de Aziatische range (fade, "Judas swing"): Aziatische range = 19:00-01:59 NY.
    02:00-04:59 NY: M5 prikt boven de Aziatische high en sluit er weer onder → SHORT (spiegel: onder de low →
    LONG); stop = uiterste van de prik ± 0,1×ATR(14, M5); doel = midden van de Aziatische range (minimaal 1R,
    anders overslaan); uit uiterlijk 08:00 NY.
 Y3 Vorige-dag high/low sweep ("CRT"): PDH/PDL = high/low van de vorige handelsdag (servertijd). 02:00-10:59 NY:
    M5 onder PDL en sluit er weer boven → LONG; stop = laagste low sinds de prik − 0,1×ATR(14, M5); doel 2R;
    spiegel voor PDH; uit uiterlijk 16:00 NY.
 Y4 "4-uursrange, 5-minuten-scalp": range = eerste 4-uurscandle van de NY-dag (00:00-03:59 NY). 04:00-15:59 NY:
    M5 sluit buiten de range en de volgende M5 sluit weer binnen → instap richting binnen; stop = uiterste van de
    uitbraak; doel 2R; uit uiterlijk 16:00 NY.
 Y5 Londen-fix-effect: SHORT van 14:30 tot 15:00 Londense tijd (half uur vóór de LBMA PM-fix); geen stop
    nodig voor de toets (tijdblok), risico-eenheid = 1×ATR(14, M5) bij instap.

Criteria (vooraf): Bonferroni over 5 → ontwikkeling t ≥ 2,58 én gem > 0; validatie en test gem > 0 en PF ≥ 1,10;
test nog positief bij 2× kosten. Split chronologisch 60/20/20 op de trades.
Gebruik: python -m research.edge_scan3 <XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY, LDN = "America/New_York", "Europe/London"
COST, MIN_RISK, T_CRIT = 0.32, 1.00, 2.58


# ------------------------------------------------------------------ hulpfuncties
def load(path) -> pd.DataFrame:
    m = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    m = m[~m.index.duplicated(keep="last")][["open", "high", "low", "close"]]
    ny = m.index.tz_convert(NY)
    m["ny_min"] = ny.hour * 60 + ny.minute
    m["srv_day"] = (ny + pd.Timedelta(hours=7)).date      # handelsdag = serverdatum
    m["ny_day"] = ny.date
    return m


def m5(df: pd.DataFrame) -> pd.DataFrame:
    r = df[["open", "high", "low", "close"]].resample("5min").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    ny = r.index.tz_convert(NY)
    r["ny_min"] = ny.hour * 60 + ny.minute
    pc = r.close.shift(1)
    tr = pd.concat([r.high - r.low, (r.high - pc).abs(), (r.low - pc).abs()], axis=1).max(axis=1)
    r["atr"] = tr.rolling(14).mean()
    return r


def simulate(m1: pd.DataFrame, t_entry, side: int, sl: float, tp: float | None, t_end) -> tuple[float, float] | None:
    """Volgt een trade op M1 vanaf t_entry (open) tot stop/doel/eindtijd. Geeft (bruto USD/oz, risico) of None."""
    path = m1[(m1.index >= t_entry) & (m1.index < t_end)]
    if path.empty:
        return None
    e = path.open.iloc[0]
    risk = abs(e - sl) if sl is not None else None
    if sl is not None and (risk < MIN_RISK or (side == 1 and sl >= e) or (side == -1 and sl <= e)):
        return None
    for _, b in path.iterrows():
        if sl is not None and ((side == 1 and b.low <= sl) or (side == -1 and b.high >= sl)):
            return side * (sl - e), risk
        if tp is not None and ((side == 1 and b.high >= tp) or (side == -1 and b.low <= tp)):
            return side * (tp - e), risk
    return side * (path.close.iloc[-1] - e), risk


def at(day_df: pd.DataFrame, ny_minute: int):
    """Tijdstip (UTC) van de eerste M1-candle op of na een NY-minuut binnen een dag."""
    x = day_df[day_df.ny_min >= ny_minute]
    return x.index[0] if len(x) else None


# ------------------------------------------------------------------ hypotheses
def y1_orb(m1, d5):
    out = []
    for day, g in m1.groupby("ny_day"):
        rng = g[(g.ny_min >= 570) & (g.ny_min < 600)]
        if len(rng) < 25:
            continue
        hi, lo = rng.high.max(), rng.low.min()
        g5 = d5[(d5.index.tz_convert(NY).date == day) & (d5.ny_min >= 600) & (d5.ny_min < 690)]
        for t, b in g5.iterrows():
            side = 1 if b.close > hi else (-1 if b.close < lo else 0)
            if side:
                t_in = t + pd.Timedelta(minutes=5)
                e_ref = b.close
                sl = lo if side == 1 else hi
                tp = e_ref + side * 2 * abs(e_ref - sl)
                r = simulate(m1, t_in, side, sl, tp, at(g, 960) or g.index[-1])
                if r:
                    out.append((t, side, *r))
                break
    return out


def y2_london_sweep(m1, d5):
    out = []
    days = sorted(set(m1.ny_day))
    for i in range(1, len(days)):
        day, prev = days[i], days[i - 1]
        a1 = m1[(m1.ny_day == prev) & (m1.ny_min >= 1140)]
        a2 = m1[(m1.ny_day == day) & (m1.ny_min < 120)]
        asia = pd.concat([a1, a2])
        if len(asia) < 300:
            continue
        ah, al = asia.high.max(), asia.low.min()
        mid = (ah + al) / 2
        g = m1[m1.ny_day == day]
        g5 = d5[(d5.index.tz_convert(NY).date == day) & (d5.ny_min >= 120) & (d5.ny_min < 300)]
        for t, b in g5.iterrows():
            if np.isnan(b.atr):
                continue
            if b.high > ah and b.close < ah:
                side, sl = -1, b.high + 0.1 * b.atr
            elif b.low < al and b.close > al:
                side, sl = 1, b.low - 0.1 * b.atr
            else:
                continue
            if abs(mid - b.close) < abs(b.close - sl):   # doel minder dan 1R → overslaan
                break
            r = simulate(m1, t + pd.Timedelta(minutes=5), side, sl, mid, at(g, 480) or g.index[-1])
            if r:
                out.append((t, side, *r))
            break
    return out


def y3_pd_sweep(m1, d5):
    out = []
    days = sorted(set(m1.srv_day))
    for i in range(1, len(days)):
        pdd = m1[m1.srv_day == days[i - 1]]
        if len(pdd) < 600:
            continue
        pdh, pdl = pdd.high.max(), pdd.low.min()
        g = m1[m1.srv_day == days[i]]
        if g.empty:
            continue
        ny_day = g.ny_day.iloc[-1]
        g5 = d5[(d5.index.tz_convert(NY).date == ny_day) & (d5.ny_min >= 120) & (d5.ny_min < 660)]
        ext_lo, ext_hi = math.inf, -math.inf
        for t, b in g5.iterrows():
            ext_lo, ext_hi = min(ext_lo, b.low), max(ext_hi, b.high)
            if np.isnan(b.atr):
                continue
            if ext_lo < pdl and b.close > pdl:
                side, sl = 1, ext_lo - 0.1 * b.atr
            elif ext_hi > pdh and b.close < pdh:
                side, sl = -1, ext_hi + 0.1 * b.atr
            else:
                continue
            tp = b.close + side * 2 * abs(b.close - sl)
            gd = g[g.ny_day == ny_day]   # eindtijd op dezelfde NY-datum (fix 30-11: eerst viel 16:00 op de vorige avond)
            r = simulate(m1, t + pd.Timedelta(minutes=5), side, sl, tp, at(gd, 960) or gd.index[-1])
            if r:
                out.append((t, side, *r))
            break
    return out


def y4_four_hour_range(m1, d5):
    out = []
    for day, g in m1.groupby("ny_day"):
        rng = g[g.ny_min < 240]
        if len(rng) < 200:
            continue
        hi, lo = rng.high.max(), rng.low.min()
        g5 = d5[(d5.index.tz_convert(NY).date == day) & (d5.ny_min >= 240) & (d5.ny_min < 960)]
        prev = None
        for t, b in g5.iterrows():
            if prev is not None:
                pt, pb = prev
                if pb.close > hi and b.close <= hi:
                    side, sl = -1, g5.loc[pt:t].high.max()
                elif pb.close < lo and b.close >= lo:
                    side, sl = 1, g5.loc[pt:t].low.min()
                else:
                    side = 0
                if side:
                    tp = b.close + side * 2 * abs(b.close - sl)
                    r = simulate(m1, t + pd.Timedelta(minutes=5), side, sl, tp, at(g, 960) or g.index[-1])
                    if r:
                        out.append((t, side, *r))
                    break
            prev = (t, b)
    return out


def y5_fix(m1, d5):
    out = []
    ldn = m1.index.tz_convert(LDN)
    lm = ldn.hour * 60 + ldn.minute
    df = m1.assign(lmin=lm, lday=ldn.date)
    atr5 = d5.atr
    for day, g in df.groupby("lday"):
        a = g[(g.lmin >= 870) & (g.lmin < 900)]
        if len(a) < 25:
            continue
        av = atr5[atr5.index <= a.index[0]]
        if av.empty or np.isnan(av.iloc[-1]):
            continue
        gross = -(a.close.iloc[-1] - a.open.iloc[0])
        out.append((a.index[0], -1, gross, float(av.iloc[-1])))
    return out


# ------------------------------------------------------------------ evaluatie
def st(r) -> dict:
    r = np.asarray(r, float)
    if len(r) < 2:
        return {"n": int(len(r))}
    sd = r.std(ddof=1)
    gl = -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_R": round(float(r.mean()), 3), "t": round(float(r.mean() / (sd / math.sqrt(len(r)))), 2) if sd else 0,
            "PF": round(float(r[r > 0].sum() / gl), 2) if gl else None, "winrate": round(float((r > 0).mean() * 100), 1),
            "totaal_R": round(float(r.sum()), 1)}


def evaluate(trades) -> dict:
    trades = sorted(trades)
    r1 = np.array([(g - COST) / R for _, _, g, R in trades])
    r2 = np.array([(g - 2 * COST) / R for _, _, g, R in trades])
    n = len(r1)
    i1, i2 = int(n * .6), int(n * .8)
    out = {"periode": [str(trades[0][0].date()), str(trades[-1][0].date())] if n else None,
           "ontwikkeling": st(r1[:i1]), "validatie": st(r1[i1:i2]), "test": st(r1[i2:]),
           "test_2x_kosten": st(r2[i2:]), "alle": st(r1),
           "LONG": st([x for x, tr in zip(r1, trades) if tr[1] == 1]),
           "SHORT": st([x for x, tr in zip(r1, trades) if tr[1] == -1])}
    o, v, t, t2 = out["ontwikkeling"], out["validatie"], out["test"], out["test_2x_kosten"]
    out["geslaagd"] = bool(n > 50 and o.get("gem_R", -1) > 0 and o.get("t", 0) >= T_CRIT and v.get("gem_R", -1) > 0
                           and t.get("gem_R", -1) > 0 and (v.get("PF") or 0) >= 1.10 and (t.get("PF") or 0) >= 1.10
                           and t2.get("gem_R", -1) > 0)
    return out


def main():
    m1 = load(sys.argv[1])
    d5 = m5(m1)
    res = {}
    for name, fn in (("Y1_NY_ORB", y1_orb), ("Y2_Londen_sweep_Azie", y2_london_sweep),
                     ("Y3_vorige_dag_sweep_CRT", y3_pd_sweep), ("Y4_4uursrange_5m", y4_four_hour_range),
                     ("Y5_Londen_fix_short", y5_fix)):
        tr = fn(m1, d5)
        res[name] = evaluate(tr) if tr else {"n": 0}
        print(name, json.dumps({k: res[name].get(k) for k in ("ontwikkeling", "validatie", "test", "geslaagd")}))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan3.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
