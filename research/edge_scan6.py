"""Onderzoeksronde 6 op 23 jaar M1 — VOORAF vastgelegd 06-12-2026, vóór de eerste run.

Bron ideeën: handelsgedrag eigenaar (weekend-hold 27-11, Aziatische uren) + bekende goud-'tijdzone'-effecten uit de
literatuur (goud stijgt buiten, daalt binnen de Amerikaanse uren; London-fix-effect; terugval na extreme dag).
Data: Forex Tester M1 bid (UTC) 2003-05 t/m 2024-11; servertijd = New York + 7 u (= Londen + 2 u).
Prijs op tijdstip T = open van de eerste M1-bar op of na T (max 15 min later, anders geen trade).
Kosten per trade 0,32/3650 = 0,0088% van de prijs; swap per nacht (rollover 00:00 server, woensdag 3×):
long −0,021%, short +0,0069% (Pepperstone 0,766/0,251 USD op 3650). Rendement r in % van de instapprijs.
Hypothesen (ma–vr serverdagen):
  G1 weekend-hold: koop vr 21:00 server, verkoop ma 01:30 server.
  G2 Azië-long zonder heropening: koop 01:05 server, verkoop 09:00 server (zelfde dag).
  G3 VS-uren-short: verkoop 15:30 server (08:30 NY), koop terug 23:00 server (16:00 NY).
  G4 terugval na extreme dag: vorige serverdag rendement > +1,5×ATR14% → short, < −1,5×ATR14% → long;
     01:30 → 23:30 server zelfde dag.
  G5 London-fix-short: verkoop 10:00 server (08:00 Londen), koop terug 12:30 server (10:30 Londen).
Splitsing: ontwikkeling 2003–2014, validatie 2015–2019, test 2020–2024. Pepperstone dec-2024 t/m 04-12-2026 ter info.
Criterium (Bonferroni 5 → t ≥ 2,58): ontwikkeling gem > 0 en t ≥ 2,58; validatie gem > 0; test gem > 0 en PF ≥ 1,10;
zilver bruto (zonder kosten/swap) 2003–2024 gem > 0. Haalt een hypothese alles → KANDIDAAT (eerst observatie).
Gebruik: python -m research.edge_scan6 <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> <pepperstone_XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research.owner_s1dip import load

COST = 0.32 / 3650 * 100            # % per trade
SWAP = {1: -0.766 / 3650 * 100, -1: 0.251 / 3650 * 100}


class Px:
    def __init__(self, m):
        self.idx, self.o = m.index.values, m.open.to_numpy()

    def at(self, t):
        i = np.searchsorted(self.idx, np.datetime64(t))
        if i < len(self.idx) and self.idx[i] <= np.datetime64(t + pd.Timedelta("15min")):
            return self.o[i]
        return None


def nights(t0, t1):
    n, d = 0, t0.normalize() + pd.Timedelta(days=1)
    while d <= t1:
        if 1 <= d.weekday() <= 5:              # rollover na elke handelsdag ma–vr (00:00 di–za)
            n += 3 if d.weekday() == 3 else 1  # woensdagnacht (naar donderdag) telt 3×
        d += pd.Timedelta(days=1)
    return n


def trade(px, t0, t1, side, costs=True):
    a, b = px.at(t0), px.at(t1)
    if a is None or b is None:
        return None
    r = side * (b / a - 1) * 100
    if costs:
        r += -COST + nights(t0, t1) * SWAP[side]
    return r


def days(m):
    d = pd.DatetimeIndex(m.index.normalize().unique())
    return d[d.weekday < 5]


def run(m, costs=True):
    px = Px(m)
    D = days(m)
    T = pd.Timedelta
    res = {k: [] for k in ("G1", "G2", "G3", "G4", "G5")}
    d1 = m.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    d1 = d1[d1.index.weekday < 5]
    pc = d1.close.shift(1)
    tr = pd.concat([d1.high - d1.low, (d1.high - pc).abs(), (d1.low - pc).abs()], axis=1).max(axis=1)
    atrp = (tr.rolling(14).mean() / d1.close).shift(1)
    dret = d1.close.pct_change()
    for day in D:
        if day.weekday() == 4:
            r = trade(px, day + T("21h"), day + T(days=3, hours=1, minutes=30), 1, costs)
            if r is not None:
                res["G1"].append((day, r))
        for key, a, b, s in (("G2", "1h05min", "9h", 1), ("G3", "15h30min", "23h", -1), ("G5", "10h", "12h30min", -1)):
            r = trade(px, day + T(a), day + T(b), s, costs)
            if r is not None:
                res[key].append((day, r))
        prev = d1.index[d1.index < day]
        if len(prev) and np.isfinite(atrp.get(prev[-1], np.nan)):
            x, lim = dret[prev[-1]], 1.5 * atrp[prev[-1]]
            side = -1 if x > lim else (1 if x < -lim else 0)
            if side:
                r = trade(px, day + T("1h30min"), day + T("23h30min"), side, costs)
                if r is not None:
                    res["G4"].append((day, r))
    return {k: pd.Series([r for _, r in v], index=pd.DatetimeIndex([d for d, _ in v])) for k, v in res.items()}


def summ(s):
    r = np.asarray(s, float)
    if len(r) < 3:
        return {"n": int(len(r))}
    gw, gl = r[r > 0].sum(), -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_pct": round(float(r.mean()), 4),
            "t": round(float(r.mean() / r.std(ddof=1) * math.sqrt(len(r))), 2),
            "PF": round(float(gw / gl), 3) if gl else None, "winst_pct": round(float((r > 0).mean() * 100), 1)}


def split(s):
    y = s.index.year
    return {"ontwikkeling": summ(s[y <= 2014]), "validatie": summ(s[(y >= 2015) & (y <= 2019)]),
            "test": summ(s[y >= 2020])}


def main(a):
    g = run(load(a[0], end="2024-12-01"))
    sv = run(load(a[1], end="2024-12-01"), costs=False)
    pp = run(load(a[2]))
    out = {}
    for k in g:
        sp = split(g[k])
        o, v, t = sp["ontwikkeling"], sp["validatie"], sp["test"]
        ok = bool(o.get("gem_pct", -1) > 0 and o.get("t", 0) >= 2.58 and v.get("gem_pct", -1) > 0
                  and t.get("gem_pct", -1) > 0 and (t.get("PF") or 0) >= 1.10 and summ(sv[k]).get("gem_pct", -1) > 0)
        out[k] = {**sp, "zilver_bruto": summ(sv[k]), "pepperstone_info": summ(pp[k]), "geslaagd": ok}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan6.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
