"""Onderzoeksronde 5 (01-12-2026) — strategieën uit korte trading-video's/TradingView-scripts, VOORAF vastgelegd.

Opdracht eigenaar (01-12): zoek meer van dit soort video's, probeer ze uit; werkt het → meenemen, werkt het niet →
afvallen maar opslaan (zie research/STRATEGIE_CATALOGUS.md). Bronnen (beschrijvingen, geen code overgenomen):
  Z1 'XAUUSD Scalping [ChartCode]' (TradingView): EMA 9>20>50, prijs boven VWAP, bullish candle bij VWAP/EMA20, doel 1R.
  Z2 'XAUUSD 1-Minute Scalping' (TradingView): RSI(14) < 30 / > 70 tegen de extreem in, met EMA200-trendfilter.
  Z3 'TG Capital 90% win rate' (YouTube-samenvatting): EMA's gestapeld + Fair Value Gap in de Londense killzone,
     instap op 50% van de FVG ('consequent encroachment').
  Z4 Londen-openingsuur (Medium 'XAU/USD Trading Mastery'): eerste uur-candle na 08:00 Londen als kader, uitbraak.
  Z5 'PTS: Golden Edge' (TradingView): EMA 3/33-kruising met RSI > 55 / < 45.
Al eerder getest en NIET herhaald: NY-ORB, Aziatische breakout, Londen-sweep, CRT, SMC, martingale.

Eén vaste vertaling per idee, op M5 (uit M1-bid-data), tijden in New Yorkse tijd tenzij 'Londen' staat.
Algemeen (zoals ronde 3): instap op de open van de M1-candle na de signaal-M5 (Z3: limiet op 50% FVG);
raakt een candle stop én doel → stop; max. 1 trade per dag per hypothese (eerste signaal);
kosten 0,32 USD/oz; trades met risico < 1,00 USD/oz overgeslagen. R = (winst − kosten)/risico.
 Z1 03:00-11:59 NY. LONG als EMA9>EMA20>EMA50, close > sessie-VWAP (reset 00:00 NY, tick-volume), low ≤ EMA20,
    close > open en close > EMA20. Stop = low − 0,1×ATR14; doel 1R; uit uiterlijk 16:00 NY. Spiegel voor SHORT.
 Z2 03:00-11:59 NY. LONG als RSI14 < 30 en close > EMA200; SHORT als RSI14 > 70 en close < EMA200.
    Stop 1×ATR14, doel 1×ATR14, uit na 60 minuten.
 Z3 02:00-04:59 NY. EMA20>EMA50>EMA200 en bullish FVG op M5-bar i (low[i] > high[i-2], close[i] > open[i]).
    Limiet LONG op CE = (low[i]+high[i-2])/2, geldig 6 M5-bars; stop = low[i-1] − 0,1×ATR14; doel 2R;
    uit uiterlijk 11:00 NY. Spiegel voor SHORT.
 Z4 Kader = high/low 08:00-08:59 Londen. 09:00-11:59 Londen: eerste M5-slot buiten het kader → instap;
    stop = andere kaderkant; doel 2R; uit uiterlijk 16:00 Londen.
 Z5 03:00-11:59 NY. EMA3 kruist boven EMA33 en RSI14 > 55 → LONG; onder en RSI14 < 45 → SHORT.
    Stop 1×ATR14, doel 1,5×ATR14, uit uiterlijk 16:00 NY.
Criteria (vooraf, zoals ronde 3): Bonferroni over 5 → ontwikkeling t ≥ 2,58 én gem > 0; validatie en test gem > 0
en PF ≥ 1,10; test nog positief bij 2× kosten. Haalt een kandidaat dat, dan volgt de zilvertoets (bruto > 0).
Data: XAUUSD M1 dec-2024 t/m nov-2026.
Gebruik: python -m research.edge_scan5 <XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research.edge_scan3 import LDN, MIN_RISK, NY, at, evaluate, load, simulate


def m5x(path, m1) -> pd.DataFrame:
    raw = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    raw = raw[~raw.index.duplicated(keep="last")]
    r = raw.resample("5min").agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                  "tick_volume": "sum"}).dropna()
    ny = r.index.tz_convert(NY)
    r["ny_min"] = ny.hour * 60 + ny.minute
    r["ny_day"] = ny.date
    pc = r.close.shift(1)
    tr = pd.concat([r.high - r.low, (r.high - pc).abs(), (r.low - pc).abs()], axis=1).max(axis=1)
    r["atr"] = tr.rolling(14).mean()
    for n in (3, 9, 20, 33, 50, 200):
        r[f"e{n}"] = r.close.ewm(span=n, adjust=False).mean()
    d = r.close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    r["rsi"] = 100 - 100 / (1 + up / dn)
    tp = (r.high + r.low + r.close) / 3
    v = r.tick_volume.replace(0, 1)
    g = r.ny_day
    r["vwap"] = (tp * v).groupby(g).cumsum() / v.groupby(g).cumsum()
    return r


def _first_per_day(d5, lo_min, hi_min, rule):
    """Loopt per NY-dag door de M5-bars binnen het venster; rule(t, b, prev) → (side, sl, tp, t_end) of None."""
    out = []
    win = d5[(d5.ny_min >= lo_min) & (d5.ny_min < hi_min)]
    for _, g in win.groupby("ny_day"):
        for t, b in g.iterrows():
            if np.isnan(b.atr) or b.atr <= 0:
                continue
            res = rule(t, b)
            if res:
                out.append((t, *res))
                break
    return out


def run_simple(m1, cands):
    trades = []
    for t, side, sl, tp, t_end in cands:
        r = simulate(m1, t + pd.Timedelta(minutes=5), side, sl, tp, t_end)
        if r:
            trades.append((t, side, *r))
    return trades


def ny_end(m1, t, minute):
    day = t.tz_convert(NY).date()
    g = m1[m1.ny_day == day]
    return at(g, minute) or (g.index[-1] if len(g) else t + pd.Timedelta(hours=6))


def z1(m1, d5):
    def rule(t, b):
        if b.e9 > b.e20 > b.e50 and b.close > b.vwap and b.low <= b.e20 and b.close > b.open and b.close > b.e20:
            return 1, b.low - 0.1 * b.atr
        if b.e9 < b.e20 < b.e50 and b.close < b.vwap and b.high >= b.e20 and b.close < b.open and b.close < b.e20:
            return -1, b.high + 0.1 * b.atr
        return None
    c = []
    for t, side, sl in _first_per_day(d5, 180, 720, rule):
        e = d5.close.loc[t]
        c.append((t, side, sl, e + side * abs(e - sl), ny_end(m1, t, 960)))
    return run_simple(m1, c)


def z2(m1, d5):
    def rule(t, b):
        if b.rsi < 30 and b.close > b.e200:
            return 1, b.atr
        if b.rsi > 70 and b.close < b.e200:
            return -1, b.atr
        return None
    c = []
    for t, side, a in _first_per_day(d5, 180, 720, rule):
        e = d5.close.loc[t]
        c.append((t, side, e - side * a, e + side * a, t + pd.Timedelta(minutes=65)))
    return run_simple(m1, c)


def z3(m1, d5):
    out = []
    win = d5[(d5.ny_min >= 120) & (d5.ny_min < 300)]
    idx = {t: i for i, t in enumerate(d5.index)}
    for _, g in win.groupby("ny_day"):
        for t, b in g.iterrows():
            i = idx[t]
            if i < 2 or np.isnan(b.atr):
                continue
            p2, p1 = d5.iloc[i - 2], d5.iloc[i - 1]
            if b.e20 > b.e50 > b.e200 and b.low > p2.high and b.close > b.open:
                side, ce, sl = 1, (b.low + p2.high) / 2, p1.low - 0.1 * b.atr
            elif b.e20 < b.e50 < b.e200 and b.high < p2.low and b.close < b.open:
                side, ce, sl = -1, (b.high + p2.low) / 2, p1.high + 0.1 * b.atr
            else:
                continue
            risk = abs(ce - sl)
            if risk < MIN_RISK or (ce - sl) * side <= 0:
                break
            tp = ce + side * 2 * risk
            t0, t_lim = t + pd.Timedelta(minutes=5), t + pd.Timedelta(minutes=35)
            t_end = ny_end(m1, t, 660)
            path = m1[(m1.index >= t0) & (m1.index < t_end)]
            filled = False
            res = None
            for tm, m in path.iterrows():
                if not filled:
                    if tm >= t_lim:
                        break
                    if (side == 1 and m.low <= ce) or (side == -1 and m.high >= ce):
                        filled = True
                    else:
                        continue
                if (side == 1 and m.low <= sl) or (side == -1 and m.high >= sl):
                    res = side * (sl - ce); break
                if (side == 1 and m.high >= tp) or (side == -1 and m.low <= tp):
                    res = side * (tp - ce); break
            if filled:
                if res is None:
                    res = side * (path[path.index < t_end].close.iloc[-1] - ce)
                out.append((t, side, res, risk))
            break
    return out


def z4(m1, d5):
    ldn = m1.index.tz_convert(LDN)
    lm = pd.Series(ldn.hour * 60 + ldn.minute, index=m1.index)
    lday = pd.Series(ldn.date, index=m1.index)
    l5 = d5.index.tz_convert(LDN)
    d5l = d5.assign(lmin=l5.hour * 60 + l5.minute, lday=l5.date)
    trades = []
    for day, g in m1.groupby(lday):
        lmd = lm.loc[g.index]
        box = g[(lmd >= 480) & (lmd < 540)]
        if len(box) < 50:
            continue
        hi, lo = box.high.max(), box.low.min()
        g5 = d5l[(d5l.lday == day) & (d5l.lmin >= 540) & (d5l.lmin < 720)]
        end = g[lmd >= 960]
        t_end = end.index[0] if len(end) else g.index[-1]
        for t, b in g5.iterrows():
            side = 1 if b.close > hi else (-1 if b.close < lo else 0)
            if side:
                sl = lo if side == 1 else hi
                tp = b.close + side * 2 * abs(b.close - sl)
                r = simulate(m1, t + pd.Timedelta(minutes=5), side, sl, tp, t_end)
                if r:
                    trades.append((t, side, *r))
                break
    return trades


def z5(m1, d5):
    prev3 = d5.e3.shift(1) - d5.e33.shift(1)
    d5 = d5.assign(pdiff=prev3)

    def rule(t, b):
        diff = b.e3 - b.e33
        if b.pdiff <= 0 < diff and b.rsi > 55:
            return 1, b.atr
        if b.pdiff >= 0 > diff and b.rsi < 45:
            return -1, b.atr
        return None
    c = []
    for t, side, a in _first_per_day(d5, 180, 720, rule):
        e = d5.close.loc[t]
        c.append((t, side, e - side * a, e + side * 1.5 * a, ny_end(m1, t, 960)))
    return run_simple(m1, c)


def main():
    m1 = load(sys.argv[1])
    d5 = m5x(sys.argv[1], m1)
    res = {}
    for name, fn in (("Z1_VWAP_EMA_stack", z1), ("Z2_RSI_extreem_EMA200", z2), ("Z3_Londen_killzone_FVG", z3),
                     ("Z4_Londen_openingsuur", z4), ("Z5_EMA3_33_RSI", z5)):
        tr = fn(m1, d5)
        res[name] = evaluate(tr) if tr else {"n": 0}
        print(name, json.dumps({k: res[name].get(k) for k in ("alle", "validatie", "test", "geslaagd")}))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan5.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
