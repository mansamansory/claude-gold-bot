"""Robuustheidscontrole kandidaat S1 uit research/edge_scan.py: goud stijgt in het eerste Aziatische blok.

S1 = H4-blok vanaf 17:00 New Yorkse tijd (servertijd 00:00-04:00; markt heropent 01:01 server).
Controles (vooraf bedacht na de scan, geen parameterzoektocht):
 1. per kalenderjaar S1 vs. de rest van de dag (H4, 2016-2026), ook in jaren waarin goud daalde;
 2. spread-artefact: instap 0/5/15/30/60/120 min ná heropening (M1, 2 jaar) — als de winst alleen in de
    eerste minuten zit, is het een spread-effect en geen marktgedrag;
 3. handelbare regel: LONG op 01:30 server, stop 1,5×ATR(14) op H1, uit om 03:59 server; kosten 0,32 USD/oz
    plus extra spread 0 / 0,30 / 0,60 USD/oz (gevoeligheid voor bredere Aziatische spread).
Gebruik: python -m research.asia_session <XAUUSD_H4.csv> <XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"


def _t(r):
    r = np.asarray(r, float)
    return round(float(r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))), 2) if len(r) > 1 and r.std(ddof=1) else 0.0


def per_year(h4p: str) -> dict:
    h = pd.read_csv(h4p, parse_dates=["open_utc"]).set_index("open_utc")
    h = h[h.index >= "2016-06-01"]
    ny = h.index.tz_convert(NY)
    r = (h.close / h.open - 1) * 100
    s1 = ny.hour == 17
    out = {}
    for y in sorted(set(ny.year)):
        m = ny.year == y
        out[int(y)] = {"S1_gem_pct": round(float(r[m & s1].mean()), 4), "rest_gem_pct": round(float(r[m & ~s1].mean()), 4),
                       "goud_jaar_pct": round(float(((1 + r[m] / 100).prod() - 1) * 100), 1)}
    return out


def m1_checks(m1p: str) -> dict:
    m = pd.read_csv(m1p, parse_dates=["open_utc"]).set_index("open_utc")
    sv = m.index.tz_convert(NY) + pd.Timedelta(hours=7)
    m["day"], m["mins"] = sv.date, sv.hour * 60 + sv.minute
    blk = m[m.mins < 240]
    delay = {}
    for skip in (0, 5, 15, 30, 60, 120):
        r = []
        for _, g in blk.groupby("day"):
            g2 = g[g.mins >= g.mins.min() + skip]
            if len(g2) >= 5:
                r.append((g2.close.iloc[-1] / g2.open.iloc[0] - 1) * 100)
        delay[skip] = {"n": len(r), "gem_pct": round(float(np.mean(r)), 4), "t": _t(r)}
    h1 = m[["open", "high", "low", "close"]].resample("1h").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = h1.close.shift(1)
    tr = pd.concat([h1.high - h1.low, (h1.high - pc).abs(), (h1.low - pc).abs()], axis=1).max(axis=1)
    a = tr.rolling(14).mean()
    raw = []  # (bruto USD/oz, R)
    for _, g in m.groupby("day"):
        g = g[(g.mins >= 90) & (g.mins < 240)]
        if len(g) < 60:
            continue
        av = a[a.index < g.index[0]]
        if av.empty or np.isnan(av.iloc[-1]):
            continue
        R = 1.5 * av.iloc[-1]
        e = g.open.iloc[0]
        x = e - R if (g.low <= e - R).any() else g.close.iloc[-1]
        raw.append((x - e, R))
    rule = {}
    for extra in (0.0, 0.30, 0.60):
        r = np.array([(p - 0.32 - extra) / R for p, R in raw])
        rule[f"extra_spread_{extra:.2f}"] = {"n": len(r), "gem_R": round(float(r.mean()), 3), "t": _t(r),
                                             "PF": round(float(r[r > 0].sum() / -r[r <= 0].sum()), 2),
                                             "winrate": round(float((r > 0).mean() * 100), 1),
                                             "maxDD_R": round(float((np.maximum.accumulate(np.cumsum(r)) - np.cumsum(r)).max()), 1)}
    return {"instap_vertraging": delay, "regel_met_stop": rule, "periode": [str(m.index[0].date()), str(m.index[-1].date())]}


def main():
    out = {"per_jaar": per_year(sys.argv[1]), "m1": m1_checks(sys.argv[2])}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/asia_session.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
