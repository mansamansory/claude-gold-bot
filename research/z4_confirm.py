"""Bevestigingstoets Z4 (Londen-openingsuur-uitbraak, volglijst 01-12) op NIEUWE data — VOORAF vastgelegd 01-12-2026.

Data: Forex Tester M1 (bid, GMT=UTC) XAUUSD 2003-05 t/m 2024-11 — deze periode is NIET gebruikt bij de ontdekking
(ronde 5 gebruikte Pepperstone dec-2024 t/m nov-2026). Regels Z4 exact zoals in research/edge_scan5.py, ongewijzigd.
Kosten 0,32 USD/oz (ook in 2003 bij goud ~350: dat is strenger dan toen reëel — gerapporteerd, geen correctie).
Criterium: gem R > 0 met t ≥ 2,0 en PF ≥ 1,10 over de hele periode; plus in minstens 2 van de 3 tijdvakken
(2003-2010, 2011-2017, 2018-2024) gem R > 0. Zilver (bruto, zelfde regels, MIN_RISK geschaald) gem R > 0.
Haalt Z4 dit: KANDIDAAT (net als S1: eerst observatie). Anders: AFGEVALLEN.
Gebruik: python -m research.z4_confirm <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import research.edge_scan3 as es3
from research.edge_scan3 import load
from research.edge_scan5 import m5x, z4

END = "2024-12-01"


def cut(path, out):
    d = pd.read_csv(path)
    d = d[d.open_utc < END]
    d.to_csv(out, index=False)
    return out


def summ(rs):
    r = np.asarray(rs, float)
    if len(r) < 2:
        return {"n": int(len(r))}
    gw, gl = r[r > 0].sum(), -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_R": round(float(r.mean()), 4),
            "t": round(float(r.mean() / r.std(ddof=1) * math.sqrt(len(r))), 2),
            "PF": round(float(gw / gl), 3) if gl else None, "winst_pct": round(float((r > 0).mean() * 100), 1)}


def run(path, cost, min_risk):
    es3.COST, es3.MIN_RISK = cost, min_risk
    import research.edge_scan5 as es5
    es5.MIN_RISK = min_risk
    m1 = load(path)
    d5 = m5x(path, m1)
    tr = z4(m1, d5)
    rows = [(t, r) for t, side, *rest in tr for r in [rest_r(rest)]]
    s = pd.Series([r for _, r in rows], index=pd.DatetimeIndex([t for t, _ in rows]))
    per = {f"{a}-{b}": summ(s[(s.index.year >= a) & (s.index.year <= b)]) for a, b in ((2003, 2010), (2011, 2017), (2018, 2024))}
    return {"alles": summ(s), "tijdvakken": per, "per_jaar": {int(y): round(float(g.mean()), 3) for y, g in s.groupby(s.index.year)}}


def rest_r(rest):
    # simulate() in edge_scan3 geeft (winst_usd, risico); R = (winst − kosten)/risico
    pnl, risk = rest[0], rest[1]
    return (pnl - es3.COST) / risk


def main():
    g = cut(sys.argv[1], "/tmp/z4_gold.csv")
    s = cut(sys.argv[2], "/tmp/z4_silver.csv")
    res = {"goud": run(g, 0.32, 1.00), "zilver_bruto": run(s, 0.0, 1.00 * 30 / 2000)}
    a, tv = res["goud"]["alles"], res["goud"]["tijdvakken"]
    res["geslaagd"] = bool(a["gem_R"] > 0 and a["t"] >= 2.0 and (a["PF"] or 0) >= 1.10
                           and sum(v.get("gem_R", -1) > 0 for v in tv.values()) >= 2
                           and res["zilver_bruto"]["alles"]["gem_R"] > 0)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/z4_confirm.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
