"""Onderzoeksronde 9 — horizon × richting × marktregime, op 23 jaar M1. VOORAF vastgelegd 06-12-2026, vóór eerste run.

Vraag eigenaar (06-12): houden tactieken ook geen stand voor short, voor daghandel, of per week/maand? Alles in detail.
Raster (prijzen, kosten 0,0088% per trade en swap long −0,021% / short +0,0069% per nacht exact als edge_scan6):
  Horizon  D  = dag:        serverdag 01:30 → 23:00 (geen nacht)
           3D = drie dagen: slot 23:00 dag t → slot 23:00 drie handelsdagen later (elke 3e dag, niet-overlappend)
           W  = week:       maandag 01:30 → vrijdag 23:00 (4 nachten, woensdag 3× → 6 swapnachten)
  Richting LONG / SHORT
  Regime   (bekend bij instap, op afgesloten dagslots): STIJGEND = slot > SMA200 én SMA50 > SMA200;
           DALEND = slot < SMA200 én SMA50 < SMA200; anders NEUTRAAL.
  Cellen:  per horizon × richting: (a) altijd; (b) alleen in het 'meegaande' regime (LONG in STIJGEND, SHORT in DALEND);
           (c) alleen in het 'tegengestelde' regime (LONG in DALEND = koop-de-dip, SHORT in STIJGEND).
           3 × 2 × 3 = 18 hypothesen.
Splitsing: ontwikkeling 2003–14, validatie 2015–19, test 2020–24; Pepperstone dec-24 t/m nov-26 ter info.
Criterium (Bonferroni 18 → t ≥ 3,0): ontwikkeling gem > 0 en t ≥ 3,0; validatie gem > 0; test gem > 0 en PF ≥ 1,10;
zilver bruto (opgeschoond) gem > 0. Ook beschrijvend gerapporteerd: de dalingsperiode 2011-09 t/m 2015-12.
Gebruik: python -m research.edge_scan9 <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> <pepperstone_XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from research.edge_scan6 import Px, split, summ, trade
from research.edge_scan8 import clean
from research.owner_s1dip import load

T = pd.Timedelta


def regimes(m):
    d1 = m.resample("1D").agg({"close": "last"}).dropna()
    d1 = d1[d1.index.weekday < 5]
    c = d1.close
    s50, s200 = c.rolling(50).mean(), c.rolling(200).mean()
    reg = pd.Series("NEUTRAAL", index=d1.index)
    reg[(c > s200) & (s50 > s200)] = "STIJGEND"
    reg[(c < s200) & (s50 < s200)] = "DALEND"
    reg[s200.isna()] = None
    return reg, list(d1.index)


def run(m, costs=True):
    px = Px(m)
    reg, days = regimes(m)
    out = {}

    def add(key, d, r):
        if r is not None:
            out.setdefault(key, []).append((d, r))

    for i, day in enumerate(days):
        if i == 0:
            continue
        prev = days[i - 1]
        rg = reg.get(prev)
        if rg is None:
            continue
        cand = [("D", day + T("1h30min"), day + T("23h"))]
        if i + 3 < len(days) and i % 3 == 0:          # niet-overlappend (anders is t opgeblazen)
            cand.append(("3D", prev + T("23h"), days[i + 2] + T("23h")))
        if day.weekday() == 0 and i + 4 < len(days) and days[i + 4] == day + T(days=4):
            cand.append(("W", day + T("1h30min"), days[i + 4] + T("23h")))
        for hz, t0, t1 in cand:
            for side, name in ((1, "LONG"), (-1, "SHORT")):
                r = trade(px, t0, t1, side, costs)
                if r is None:
                    continue
                add(f"{hz}_{name}_altijd", day, r)
                mee = (side == 1 and rg == "STIJGEND") or (side == -1 and rg == "DALEND")
                tegen = (side == 1 and rg == "DALEND") or (side == -1 and rg == "STIJGEND")
                if mee:
                    add(f"{hz}_{name}_mee", day, r)
                if tegen:
                    add(f"{hz}_{name}_tegen", day, r)
    return {k: pd.Series([r for _, r in v], index=pd.DatetimeIndex([d for d, _ in v])).sort_index() for k, v in out.items()}


def main(a):
    g = run(load(a[0], end="2024-12-01"))
    sv = run(clean(load(a[1], end="2024-12-01")), costs=False)
    pp = run(load(a[2]))
    res = {}
    for k in sorted(g):
        sp = split(g[k])
        o, v, t = sp["ontwikkeling"], sp["validatie"], sp["test"]
        s = g[k]
        fall = s[(s.index >= "2011-09-01") & (s.index < "2016-01-01")]
        ok = bool(o.get("gem_pct", -1) > 0 and o.get("t", 0) >= 3.0 and v.get("gem_pct", -1) > 0
                  and t.get("gem_pct", -1) > 0 and (t.get("PF") or 0) >= 1.10
                  and summ(sv.get(k, pd.Series(dtype=float))).get("gem_pct", -1) > 0)
        res[k] = {**sp, "daling_2011_2015": summ(fall), "zilver_bruto": summ(sv.get(k, pd.Series(dtype=float))),
                  "pepperstone_info": summ(pp.get(k, pd.Series(dtype=float))), "geslaagd": ok}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan9.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
