"""S1 — exacte live-regel op 23 jaar minuutdata. VOORAF vastgelegd 06-12-2026, vóór de eerste run.

Doel: de handelbare S1-regel (zoals strategy/s1_observer.py hem live meet) toetsen op data die bij de ontdekking
NIET als minuutdata beschikbaar was: Forex Tester M1 2003-05 t/m 2024-11 (bid, UTC). Pepperstone dec-2024 t/m
04-12-2026 apart gerapporteerd (bevat de periode waarop S1 deels ontdekt is → alleen ter info).
Regel (servertijd = New York + 7 u), ma–vr:
  instap 01:30 server: ask = open(M1 01:30, bid) + 0,17 (gemeten mediane spread 01:30); geen bar om 01:30–01:44 → geen meting.
  stop = ask − 1,5 × ATR14(H1), laatste afgesloten H1 vóór 01:30, gecontroleerd op bid (low ≤ stop → uit op stop).
  uit 03:59 server tegen bid-close van die minuut (of laatste bar ervoor).
  R = (uit_bid − ask − 0,07) / (1,5 × ATR).   (0,07 = slippage/kosten zoals live)
Criterium (één hypothese): gem R > 0, t ≥ 2,0, PF ≥ 1,05, ≥ 2 van 3 tijdvakken (2003-10, 2011-17, 2018-24) positief,
zilver bruto (spread 0, kosten 0) gem R > 0. Ook gerapporteerd: 2× kosten (spread 0,34 + 0,14).
Uitslag bepaalt alleen het oordeel over S1; de live-observatie loopt hoe dan ook door tot 22-02-2027.
Gebruik: python -m research.s1_long <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> <pepperstone_XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research.owner_s1dip import load, report, summ


def s1(m: pd.DataFrame, spread=0.17, slip=0.07):
    h1 = m.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = h1.close.shift(1)
    tr = pd.concat([h1.high - h1.low, (h1.high - pc).abs(), (h1.low - pc).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    out = []
    lo, cl = m.low.to_numpy(), m.close.to_numpy()
    idx = m.index.values
    for day in pd.DatetimeIndex(m.index.normalize().unique()):
        if day.weekday() > 4:
            continue
        a = atr.asof(day + pd.Timedelta("59min"))
        if not np.isfinite(a):
            continue
        t0 = (day + pd.Timedelta("1h30min")).to_datetime64()
        i0 = np.searchsorted(idx, t0)
        if i0 >= len(idx) or idx[i0] >= (day + pd.Timedelta("1h45min")).to_datetime64():
            continue
        ask = m.open.iat[i0] + spread
        R = 1.5 * a
        stop = ask - R
        i_end = np.searchsorted(idx, (day + pd.Timedelta("3h59min")).to_datetime64(), side="right")
        if i_end <= i0:
            continue
        hit = np.nonzero(lo[i0:i_end] <= stop)[0]
        exit_bid = stop if len(hit) else cl[i_end - 1]
        out.append((day, (exit_bid - ask - slip) / R))
    return pd.Series([r for _, r in out], index=pd.DatetimeIndex([d for d, _ in out]))


def main(a):
    gold = load(a[0], end="2024-12-01")
    res = {"goud_2003_2024": report(s1(gold)),
           "goud_2003_2024_2x_kosten": summ(s1(gold, 0.34, 0.14)),
           "zilver_bruto": summ(s1(load(a[1], end="2024-12-01"), 0.0, 0.0)),
           "pepperstone_2024_2026_info": summ(s1(load(a[2])))}
    g, tv = res["goud_2003_2024"]["alles"], res["goud_2003_2024"]["tijdvakken"]
    res["geslaagd"] = bool(g["gem_R"] > 0 and g["t"] >= 2.0 and (g["PF"] or 0) >= 1.05
                           and sum(v.get("gem_R", -1) > 0 for v in tv.values()) >= 2
                           and res["zilver_bruto"]["gem_R"] > 0)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/s1_long.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items()}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
