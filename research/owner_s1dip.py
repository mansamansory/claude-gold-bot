"""Toets 'S1-dip' (methode eigenaar 02-12-2026) — VOORAF vastgelegd 02-12-2026, vóór de eerste run.

Aanleiding: eigenaar kocht op 02-12 na de S1-melding (01:30 server, ask 3601,90, stop 1,5×ATR = 27,61) twee keer
later en lager in (±0,5× stopafstand onder de signaalprijs), SL ±1,25× en TP ±1,0× de stopafstand, en hield vast tot
TP (07:25 server). Uitleg eigenaar: SL/TP 'op basis van wat het signaal aangaf', alleen andere instapprijs.
Vertaling (D = 1,5 × ATR14 op H1 uit de laatste afgesloten H1 vóór 01:30 server; servertijd = New York + 7 u):
  P0 signaalprijs = M1-open 01:30 server.
  O1 'S1-dip' : limiet-KOOP op P0 − 0,5·D, geldig 01:30–03:59 server. SL = instap − 1,25·D, TP = instap + 1,0·D,
                uiterlijk sluiten 11:59 server (eind Londense ochtend).
  O2 'S1-hold' (vergelijking, zelfde zonder dip): koop op P0, SL/TP/eindtijd als O1.
Kosten 0,32 USD/oz per trade (spread+slippage, zoals al het onderzoek), prijzen bid. Raakt een M1-candle SL én TP
→ SL eerst; op de instapcandle van een limiet telt alleen de SL. R = (winst − kosten)/(1,25·D). Ma–vr serverdagen.
Data: Forex Tester M1 2003-05 t/m 2024-11 (hoofdtoets) + Pepperstone dec-2024 t/m nov-2026 (aanvulling, apart).
Criterium per variant (Bonferroni 2 varianten → t ≥ 2,24): gem R > 0, t ≥ 2,24, PF ≥ 1,10, ≥ 2 van 3 tijdvakken
(2003-10, 2011-17, 2018-24) positief, zilver bruto gem R > 0. Haalt een variant dit → KANDIDAAT (eerst observatie).
Gebruik: python -m research.owner_s1dip <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> [<pepperstone_XAUUSD_M1.csv>]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"


def load(path, end=None, start=None):
    d = pd.read_csv(path, usecols=["open_utc", "open", "high", "low", "close"], parse_dates=["open_utc"])
    d = d.drop_duplicates("open_utc", keep="last").sort_values("open_utc")
    if start:
        d = d[d.open_utc >= pd.Timestamp(start, tz="UTC")]
    if end:
        d = d[d.open_utc < pd.Timestamp(end, tz="UTC")]
    srv = d.open_utc.dt.tz_convert(NY).dt.tz_localize(None) + pd.Timedelta(hours=7)
    return d.set_index(srv)[["open", "high", "low", "close"]]


def trades(m: pd.DataFrame, cost: float, dip: float):
    h1 = m.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = h1.close.shift(1)
    tr = pd.concat([h1.high - h1.low, (h1.high - pc).abs(), (h1.low - pc).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    out = []
    o, h, l, c = (m[k].to_numpy() for k in ("open", "high", "low", "close"))
    idx = m.index
    days = pd.DatetimeIndex(idx.normalize().unique())
    pos = np.searchsorted(idx.values, days.values)
    for k, day in enumerate(days):
        if day.weekday() > 4:
            continue
        t0, t_lim, t_end = day + pd.Timedelta("1h30min"), day + pd.Timedelta("3h59min"), day + pd.Timedelta("11h59min")
        a = atr.asof(day + pd.Timedelta("59min"))      # laatste afgesloten H1 vóór 01:30 (00:00-uur ontbreekt vaak: dagpauze)
        if a is None or not np.isfinite(a):
            continue
        lo_i = pos[k]
        hi_i = pos[k + 1] if k + 1 < len(pos) else len(idx)
        seg = idx[lo_i:hi_i]
        i0 = lo_i + np.searchsorted(seg.values, t0.to_datetime64())
        if i0 >= hi_i or idx[i0] != t0:
            continue
        D = 1.5 * a
        p0 = o[i0]
        i_end = lo_i + np.searchsorted(seg.values, t_end.to_datetime64(), side="right")
        i_lim = lo_i + np.searchsorted(seg.values, t_lim.to_datetime64(), side="right")
        if dip > 0:
            lvl = p0 - dip * D
            hit = np.nonzero(l[i0:i_lim] <= lvl)[0]
            if not len(hit):
                continue
            ie, entry = i0 + hit[0], lvl
        else:
            ie, entry = i0, p0
        sl, tp = entry - 1.25 * D, entry + 1.0 * D
        res = None
        for j in range(ie, i_end):
            if l[j] <= sl:
                res = sl - entry; break
            if h[j] >= tp and not (j == ie and dip > 0):   # instapcandle bij limiet: alleen SL (voorzichtig)
                res = tp - entry; break
        if res is None:
            res = c[i_end - 1] - entry
        out.append((day, (res - cost) / (1.25 * D)))
    return pd.Series([r for _, r in out], index=pd.DatetimeIndex([d for d, _ in out]))


def summ(r):
    r = np.asarray(r, float)
    if len(r) < 2:
        return {"n": int(len(r))}
    gw, gl = r[r > 0].sum(), -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_R": round(float(r.mean()), 4),
            "t": round(float(r.mean() / r.std(ddof=1) * math.sqrt(len(r))), 2),
            "PF": round(float(gw / gl), 3) if gl else None, "winst_pct": round(float((r > 0).mean() * 100), 1)}


def report(s):
    tv = {f"{a}-{b}": summ(s[(s.index.year >= a) & (s.index.year <= b)]) for a, b in ((2003, 2010), (2011, 2017), (2018, 2024))}
    return {"alles": summ(s), "tijdvakken": tv, "per_jaar": {int(y): round(float(g.mean()), 3) for y, g in s.groupby(s.index.year)}}


def main(a):
    gold = load(a[0], end="2024-12-01")
    silver = load(a[1], end="2024-12-01")
    res = {}
    for name, dip in (("O1_S1_dip", 0.5), ("O2_S1_hold", 0.0)):
        g = report(trades(gold, 0.32, dip))
        sv = summ(trades(silver, 0.0, dip))
        al, tv = g["alles"], g["tijdvakken"]
        ok = bool(al.get("gem_R", -1) > 0 and al.get("t", 0) >= 2.24 and (al.get("PF") or 0) >= 1.10
                  and sum(v.get("gem_R", -1) > 0 for v in tv.values()) >= 2 and sv.get("gem_R", -1) > 0)
        res[name] = {"goud_2003_2024": g, "zilver_bruto": sv, "geslaagd": ok}
        if len(a) > 2:
            res[name]["pepperstone_2024_2026"] = summ(trades(load(a[2]), 0.32, dip))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/owner_s1dip.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
