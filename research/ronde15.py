"""Ronde 15 (vooraf vastgelegd: research/prereg_ronde15.md, 15-12-2026).

Gebruik: python -m research.ronde15 <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan8 import clean
from research.edge_scan_s import COST_F, daily, evaluate, st
from research.ronde14_voorsprong import h14c, load_v

T = pd.Timedelta


def at(series, times, tol="2min"):
    k = np.minimum(series.index.searchsorted(times), len(series) - 1)
    ok = (series.index[k] - times) <= T(tol)
    ok &= series.index[k] >= times
    return np.where(ok, series.to_numpy()[k], np.nan)


def h15b(m, costs=True):
    o = m.open
    days = pd.DatetimeIndex(m.index.normalize().unique())
    days = days[days.weekday < 5]
    pts = pd.DatetimeIndex([d + T(hours=h) for d in days for h in range(2, 9)])
    p0, p1, p2 = at(o, pts - T("60min")), at(o, pts), at(o, pts + T("120min"))
    r = pd.Series(np.log(p1 / p0), index=pts)
    sd = r.groupby(r.index.hour).transform(lambda s: s.rolling(20, min_periods=15).std().shift(1)).to_numpy()
    out = []
    for k, t in enumerate(pts):
        if np.isnan(r.iloc[k]) or np.isnan(sd[k]) or np.isnan(p2[k]) or abs(r.iloc[k]) <= 3 * sd[k]:
            continue
        side = -1 if r.iloc[k] > 0 else 1
        out.append((t, side, side * (p2[k] / p1[k] - 1) * 100 - (COST_F * 100 if costs else 0)))
    return out


def h15f(m, costs=True):
    o = m.open
    d = daily(m[["open", "high", "low", "close"]])
    atrp = (d.atr / d.close).shift(1)
    out = []
    for day in d.index:
        a0, a1, x = at(o, pd.DatetimeIndex([day + T("1h30min"), day + T("9h"), day + T("16h")]), "15min")
        f = atrp.get(day, np.nan)
        if np.isnan(a0) or np.isnan(a1) or np.isnan(x) or np.isnan(f):
            continue
        a = a1 / a0 - 1
        if abs(a) <= 0.5 * f:
            continue
        side = -1 if a > 0 else 1
        out.append((day, side, side * (x / a1 - 1) * 100 - (COST_F * 100 if costs else 0)))
    return out


def verdict(r, req_t):
    o, v, t = r["ontwikkeling"], r["validatie"], r["test"]
    a = bool(o.get("gem_R", -1) > 0 and o.get("t", 0) >= req_t and v.get("gem_R", -1) > 0
             and t.get("gem_R", -1) > 0 and (t.get("PF") or 0) >= 1.10)
    b = bool(o.get("t", 0) >= 2.58 and v.get("t", 0) >= 1.65 and t.get("t", 0) >= 1.65)
    return a, b


def main(gold, silver):
    req_t = teller.register("ronde15", 3, "2026-12-15")
    g_all = load_v(gold, end="2026-11-01")
    g = g_all[g_all.index < "2024-12-01"]
    s = clean(load_v(silver))
    res = {"vereiste_t": round(req_t, 2)}

    _, down_s = h14c(s, daily(s[["open", "high", "low", "close"]]))
    zil = st([x[2] for x in down_s if x[0].year <= 2024])
    _, down_g = h14c(g_all, daily(g_all[["open", "high", "low", "close"]]))
    kluis = st([x[2] for x in down_g if x[0] >= pd.Timestamp("2025-01-01")])
    res["H15A_W3_na_weekenddaling"] = {"zilver_2003_2024": zil, "goud_kluis_2025_2026": kluis,
                                       "geslaagd": bool(zil.get("gem_R", -1) > 0 and zil.get("t", 0) >= 1.65
                                                        and kluis.get("gem_R", -1) > 0)}
    for name, fn in (("H15B_liquiditeitsschok_terug", h15b), ("H15F_azie_overreactie_terug", h15f)):
        r = evaluate(fn(g), req_t)
        r["zilver_bruto"] = st([x[2] for x in fn(s, costs=False)])
        a, b = verdict(r, req_t)
        r["route_A"], r["route_B"] = a, b
        r["geslaagd"] = bool((a or b) and r["zilver_bruto"].get("gem_R", -1) > 0)
        res[name] = r
    Path("research/data/ronde15_resultaat.json").write_text(json.dumps(res, indent=1, default=str))
    for k, v in res.items():
        print(k, json.dumps({x: v.get(x) for x in ("ontwikkeling", "validatie", "test", "zilver_bruto", "route_A",
                                                   "route_B", "zilver_2003_2024", "goud_kluis_2025_2026", "geslaagd")
                             if isinstance(v, dict) and x in v} if isinstance(v, dict) else v, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
