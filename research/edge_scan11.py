"""Ronde 11 (wekelijks, 13-12-2026) — VOORAF vastgelegd volgens research/PROTOCOL.md, vóór de eerste run.

Bronnen deze week: World Gold Council GoldHub (2020: COMEX-contract staat vóór first notice onder druk door doorrollen);
Barchart / NinjaTrader (longs sluiten ±2 dagen vóór first notice); TradingView/Kitco/Forex.com-analyses van grote
dagdalingen ('typische rebound', óf 'verkoop in de rebound'). Journal (/dagboek): nog leeg (v_1112 nog niet gestart).
Data: Forex Tester M1 → D1 op serverdag (slot 17:00 NY). Splitsing op jaar van instap: 2003-14 / 2015-19 / 2020-24.
Kosten 0,32/3650 × prijs; swap per nacht (long −0,766 / short +0,251 per 3650, wo→do 3×). R = netto / ATR(20) D1.

COMEX-goud leveringsmaanden: feb, apr, jun, aug, okt, dec. First notice day (FND) = laatste handelsdag (ma-vr,
serverdagen in de data) van de maand vóór de leveringsmaand (jan, mrt, mei, jul, sep, nov).
 Z1 Short vóór FND (doorrol-druk): SHORT op het slot 5 handelsdagen vóór FND, uit op het slot 2 handelsdagen vóór FND.
 Z2 Long na het doorrollen: LONG op het slot 1 handelsdag vóór FND, uit op het slot 3 handelsdagen ná FND.
 Z3 Rebound na grote daling: dag met slot − vorig slot ≤ −2 × ATR(20) (van de dag ervoor) → LONG op dat slot,
    uit op het slot 2 handelsdagen later.
 Z4 Verkopen in de rebound: grote daling (als Z3) op dag D, dag D+1 sluit hoger dan D → SHORT op het slot van D+1,
    uit op het slot van D+3.
Criterium: ontwikkeling gem R > 0 en t ≥ vereiste t (teller na registratie van deze 4); validatie gem R > 0;
test gem R > 0 en PF ≥ 1,10; zilver (opgeschoond, ≤ 2024) gem R > 0.
Gebruik: python -m research.edge_scan11 <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from research import teller
from research.edge_scan8 import clean
from research.edge_scan_s import COST_F, SWL, SWS, daily, evaluate, nights, st
from research.owner_s1dip import load


def trade(d, i, j, side):
    C, A, idx = d.close.to_numpy(), d.atr.to_numpy(), d.index
    if j >= len(d) or i < 1 or np.isnan(A[i - 1]):
        return None
    e, x = C[i], C[j]
    pnl = side * (x - e) - COST_F * e + (SWL if side == 1 else SWS) * e * nights(idx[i], idx[j])
    return (idx[i], side, pnl / A[i - 1])


def fnd_positions(d):
    out = []
    ym = list(zip(d.index.year, d.index.month))
    for k in range(len(d) - 1):
        if ym[k] != ym[k + 1] and d.index[k].month in (1, 3, 5, 7, 9, 11):
            out.append(k)
    return out


def z1(d):
    return [t for k in fnd_positions(d) if (t := trade(d, k - 5, k - 2, -1))]


def z2(d):
    return [t for k in fnd_positions(d) if (t := trade(d, k - 1, k + 3, 1))]


def big_drops(d):
    C, A = d.close.to_numpy(), d.atr.to_numpy()
    return [i for i in range(21, len(d)) if not np.isnan(A[i - 1]) and C[i] - C[i - 1] <= -2 * A[i - 1]]


def z3(d):
    out, nxt = [], -1
    for i in big_drops(d):
        if i <= nxt:
            continue
        t = trade(d, i, i + 2, 1)
        if t:
            out.append(t)
            nxt = i + 2
    return out


def z4(d):
    C = d.close.to_numpy()
    out, nxt = [], -1
    for i in big_drops(d):
        if i + 1 >= len(d) or i + 1 <= nxt or C[i + 1] <= C[i]:
            continue
        t = trade(d, i + 1, i + 3, -1)
        if t:
            out.append(t)
            nxt = i + 3
    return out


HYP = (("Z1_short_voor_FND", z1), ("Z2_long_na_doorrol", z2), ("Z3_rebound_na_grote_daling", z3),
       ("Z4_verkopen_in_rebound", z4))


def main(gold, silver):
    req = teller.register("ronde 11 (FND-doorrol, grote daling) 13-12", 4, "2026-12-13")
    dg = daily(load(gold, end="2026-11-01"))
    ds = daily(clean(load(silver, end="2026-11-01")))
    res = {"vereiste_t": round(req, 2)}
    for name, fn in HYP:
        r = evaluate(fn(dg), req)
        r["zilver"] = st([x[2] for x in fn(ds) if x[0].year <= 2024])
        r["geslaagd"] = bool(r["geslaagd_goud"] and r["zilver"].get("gem_R", -1) > 0)
        res[name] = r
        print(name, json.dumps({k: r[k] for k in ("ontwikkeling", "validatie", "test", "zilver", "geslaagd")}), flush=True)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan11.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
