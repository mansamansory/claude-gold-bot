"""Ronde S (seizoen + herkansing) — VOORAF vastgelegd 08-12-2026 volgens research/PROTOCOL.md, vóór de eerste run.

Aanleiding: kerst- en januari-effect staan op de volglijst (ronde 6/9: niet significant, wel positief); de twee zwakke
kandidaten uit ronde 3 (Y1 NY-ORB) en ronde 4 (V4 H4-pullback) waren alleen op 2 resp. 10 jaar getoetst.
Data: Forex Tester M1 bid (UTC), servertijd = NY + 7 u. Ontwikkeling 2003-14, validatie 2015-19, test 2020-24
(jaar van de INSTAP). Kosten 0,32/3650 × prijs per trade; swap per nacht long −0,766 / short +0,251 per 3650,
rollover di-za, woensdag→donderdag 3×. Resultaat per trade in R (risico-eenheid per hypothese hieronder).

 S1 Kerstdrift LONG: instap op het slot van de eerste serverhandelsdag met datum ≥ 15-12; uit op het slot van de
    laatste serverhandelsdag van december. Risico-eenheid = ATR(20) van D1 bij instap. 1 trade per jaar.
 S2 Januari-effect LONG: instap op het slot van de laatste serverhandelsdag van december; uit op het slot van de
    laatste serverhandelsdag van januari. Risico-eenheid = ATR(20) D1 bij instap. 1 trade per jaar.
 S3 Y1 NY-ORB (regels ronde 3 ongewijzigd): range = hoog/laag 09:30-09:59 NY (M1, ≥ 25 minuten aanwezig); eerste
    M5-slot 10:00-11:29 NY buiten de range → instap op de open van de volgende minuut-candle in die richting; stop =
    andere kant van de range; doel 2R vanaf het M5-slot; uit uiterlijk 16:00 NY. Afwijking (vooraf gemeld): de
    minimale stop is 0,03% van de prijs i.p.v. vast 1,00 USD (prijs liep 340 → 4000), en kosten/swap schalen mee.
 S4 V4 H4-pullback (regels ronde 4 ongewijzigd, functie research.edge_scan4.run): H4-candles uit M1 op servertijd
    (00/04/08/12/16/20), alleen LONG, steun = laagste low 20 candles, aanraking ≤ steun + 0,5×ATR in de laatste 5,
    twee bullish imbalance-candles, stop steun − 0,2×ATR, doel 2R, max 30 candles.

Criterium per hypothese: ontwikkeling gem R > 0 en t ≥ vereiste t uit research/teller.py (na registratie van deze 4);
validatie gem R > 0; test gem R > 0 en PF ≥ 1,10; zilver (opgeschoond) gem R > 0 over alles.
Voor S1/S2 (1 trade per jaar) is het criterium in de praktijk vrijwel onhaalbaar; dat is vooraf bekend en bewust zo:
een seizoenseffect moet even sterk bewezen worden als elk ander idee. Uitkomst ook als 'positief in x van y jaren'.
Kluis (Pepperstone, dec-2024 →) en dec-2025/jan-2026 worden alleen gemeld, niet als criterium.
Gebruik: python -m research.edge_scan_s <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan8 import clean
from research.owner_s1dip import load

NY = "America/New_York"
COST_F, SWL, SWS = 0.32 / 3650, -0.766 / 3650, 0.251 / 3650


def nights(t0: pd.Timestamp, t1: pd.Timestamp) -> int:
    n, d = 0, t0.normalize()
    while d < t1.normalize():
        d += pd.Timedelta(days=1)
        wd = d.weekday()               # rollover bij het begin van serverdag di..za (wo→do telt 3×)
        n += 3 if wd == 3 else (1 if wd in (1, 2, 4, 5) else 0)
    return n


def daily(m: pd.DataFrame) -> pd.DataFrame:
    d = m.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    d = d[d.index.weekday < 5]
    pc = d.close.shift(1)
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(20).mean()
    return d


def seasonal(d: pd.DataFrame, kind: str):
    out = []
    for y in sorted(set(d.index.year)):
        if kind == "S1":
            a = d[(d.index >= f"{y}-12-15") & (d.index <= f"{y}-12-31")]
            if len(a) < 5:
                continue
            t0, t1 = a.index[0], a.index[-1]
        else:
            dec = d[(d.index >= f"{y}-12-01") & (d.index <= f"{y}-12-31")]
            jan = d[(d.index >= f"{y + 1}-01-01") & (d.index <= f"{y + 1}-01-31")]
            if len(dec) < 5 or len(jan) < 10:
                continue
            t0, t1 = dec.index[-1], jan.index[-1]
        e, x, atr = d.close[t0], d.close[t1], d.atr[t0]
        if np.isnan(atr):
            continue
        pnl = x - e - COST_F * e + SWL * e * nights(t0, t1)
        out.append((t0, 1, pnl / atr))
    return out


def m5(m):
    return m.resample("5min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def y1(m: pd.DataFrame):
    """m: M1 op servertijd (naive). NY-minuut = servertijd − 7 u."""
    idx = m.index.values
    O, H, L, C = (m[k].to_numpy() for k in ("open", "high", "low", "close"))
    f5 = m5(m)
    out = []
    for day in pd.DatetimeIndex(m.index.normalize().unique()):
        if day.weekday() > 4:
            continue
        s = day + pd.Timedelta(hours=7)                          # 00:00 NY in servertijd
        a, b = np.searchsorted(idx, np.datetime64(s + pd.Timedelta("9h30min"))), np.searchsorted(idx, np.datetime64(s + pd.Timedelta("10h")))
        if b - a < 25:
            continue
        hi, lo = H[a:b].max(), L[a:b].min()
        g5 = f5[(f5.index >= s + pd.Timedelta("10h")) & (f5.index < s + pd.Timedelta("11h30min"))]
        for t, bar in g5.iterrows():
            side = 1 if bar.close > hi else (-1 if bar.close < lo else 0)
            if not side:
                continue
            q = np.searchsorted(idx, np.datetime64(t + pd.Timedelta(minutes=5)))
            z = np.searchsorted(idx, np.datetime64(s + pd.Timedelta("16h")))
            if q >= z:
                break
            e, sl = O[q], (lo if side == 1 else hi)
            tp = bar.close + side * 2 * abs(bar.close - sl)
            risk = abs(e - sl)
            if risk < 0.0003 * e or (side == 1 and sl >= e) or (side == -1 and sl <= e):
                break
            res = None
            for k in range(q, z):
                if (side == 1 and L[k] <= sl) or (side == -1 and H[k] >= sl):
                    res = (sl - e) * side
                    break
                if (side == 1 and H[k] >= tp) or (side == -1 and L[k] <= tp):
                    res = (tp - e) * side
                    break
            if res is None:
                res = (C[z - 1] - e) * side
            out.append((t, side, (res - COST_F * e) / risk))
            break
    return out


def v4(m: pd.DataFrame):
    from research.edge_scan4 import run
    h4 = m.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return [(t, 1, r) for t, r, _ in run(h4, "V4", 30)]


def st(r):
    r = np.asarray(r, float)
    if len(r) < 2:
        return {"n": int(len(r))}
    sd = r.std(ddof=1)
    gl = -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_R": round(float(r.mean()), 3), "t": round(float(r.mean() / sd * math.sqrt(len(r))), 2) if sd else 0,
            "PF": round(float(r[r > 0].sum() / gl), 2) if gl else None, "positief_pct": round(float((r > 0).mean() * 100), 1)}


def split(tr, years):
    return [x[2] for x in tr if years[0] <= x[0].year <= years[1]]


def evaluate(tr, req_t):
    dev, val, tst = split(tr, (2003, 2014)), split(tr, (2015, 2019)), split(tr, (2020, 2024))
    out = {"ontwikkeling": st(dev), "validatie": st(val), "test": st(tst), "na_2024_info": st(split(tr, (2025, 2026))),
           "LONG": st([x[2] for x in tr if x[1] == 1 and x[0].year <= 2024]),
           "SHORT": st([x[2] for x in tr if x[1] == -1 and x[0].year <= 2024])}
    o, v, t = out["ontwikkeling"], out["validatie"], out["test"]
    out["geslaagd_goud"] = bool(o.get("gem_R", -1) > 0 and o.get("t", 0) >= req_t and v.get("gem_R", -1) > 0
                                and t.get("gem_R", -1) > 0 and (t.get("PF") or 0) >= 1.10)
    return out


def main(gold, silver):
    req_t = teller.register("ronde S (seizoen + herkansing Y1/V4) 08-12", 4, "2026-12-08")
    g = load(gold, end="2026-11-01")
    s = clean(load(silver, end="2026-11-01"))
    res = {"vereiste_t": round(req_t, 2)}
    for name, fn in (("S1_kerstdrift", lambda m: seasonal(daily(m), "S1")), ("S2_januari", lambda m: seasonal(daily(m), "S2")),
                     ("S3_Y1_NY_ORB", y1), ("S4_V4_H4", v4)):
        tr = fn(g)
        r = evaluate(tr, req_t)
        if name.startswith(("S1", "S2")):
            r["per_jaar"] = {int(t.year): round(float(x), 2) for t, _, x in tr}
        zs = [x[2] for x in fn(s) if x[0].year <= 2024]
        r["zilver"] = st(zs)
        r["geslaagd"] = bool(r["geslaagd_goud"] and r["zilver"].get("gem_R", -1) > 0)
        res[name] = r
        print(name, json.dumps({k: r[k] for k in ("ontwikkeling", "validatie", "test", "zilver", "geslaagd")}), flush=True)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan_s.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
