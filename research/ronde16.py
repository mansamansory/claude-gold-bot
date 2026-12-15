"""Ronde 16 — feestdagen-goudvraag (vooraf vastgelegd: research/prereg_ronde16.md).
Gebruik: python -m research.ronde16 <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import Px, summ, trade
from research.edge_scan8 import clean
from research.feestdagen import all_festivals
from research.owner_s1dip import load

T = pd.Timedelta


def windows(m, fest):
    days = pd.DatetimeIndex(m.index.normalize().unique())
    days = days[days.weekday < 5]
    out = []
    for name, ds in fest.items():
        for f in ds:
            f = pd.Timestamp(f)
            before = days[days < f]
            if len(before) < 7:
                continue
            out.append((name, f, before[-6], before[-1]))
    return out


def run(m, wins, costs=True):
    px = Px(m)
    res = []
    for name, f, a, b in wins:
        r = trade(px, a + T("23h"), b + T("23h"), 1, costs)
        if r is not None:
            res.append((name, f, r))
    return res


def split3(rows):
    s = pd.Series([r for _, _, r in rows], index=pd.DatetimeIndex([f for _, f, _ in rows])).sort_index()
    y = s.index.year
    return {"ontwikkeling": summ(s[y <= 2014]), "validatie": summ(s[(y >= 2015) & (y <= 2019)]),
            "test": summ(s[(y >= 2020) & (y <= 2024)])}


def verdict(sp, req_t):
    o, v, t = sp["ontwikkeling"], sp["validatie"], sp["test"]
    a = bool(o.get("gem_pct", -1) > 0 and o.get("t", 0) >= req_t and v.get("gem_pct", -1) > 0
             and t.get("gem_pct", -1) > 0 and (t.get("PF") or 0) >= 1.10)
    b = bool(o.get("t", 0) >= 2.58 and v.get("t", 0) >= 1.65 and t.get("t", 0) >= 1.65)
    return a, b


def main(gold, silver):
    req_t = teller.register("ronde16_feestdagen", 2, "2026-12-15")
    g = load(gold, end="2024-12-01")
    s = clean(load(silver, end="2024-12-01"))
    fest = all_festivals(2003, 2024)
    res = {"vereiste_t": round(req_t, 2)}
    for key, names in (("H16A_drie_feesten", ("lny", "diwali", "eid")), ("H16B_azie_lny_diwali", ("lny", "diwali"))):
        f = {k: v for k, v in fest.items() if k in names}
        rows = run(g, windows(g, f))
        sp = split3(rows)
        a, b = verdict(sp, req_t)
        zil = summ([r for _, _, r in run(s, windows(s, f), costs=False)])
        res[key] = {**sp, "zilver_bruto": zil, "route_A": a, "route_B": b,
                    "per_feest_info": {n: summ([r for k, _, r in rows if k == n]) for n in names},
                    "geslaagd": bool((a or b) and zil.get("gem_pct", -1) > 0)}
    # vergelijking: elke 5-daagse long (altijd-long-basis), zelfde kosten
    days = pd.DatetimeIndex(g.index.normalize().unique())
    days = days[days.weekday < 5]
    px = Px(g)
    base = [trade(px, days[i] + T("23h"), days[i + 5] + T("23h"), 1) for i in range(0, len(days) - 5, 5)]
    res["info_altijd_long_5d"] = summ([x for x in base if x is not None])
    Path("research/data/ronde16_resultaat.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
