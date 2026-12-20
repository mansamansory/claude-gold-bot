"""Ronde 37 — FOMC (prereg: research/prereg_ronde37_fomc.md).
Gebruik: python -m research.ronde37_fomc <goud_M1> <zilver_M1_schoon>"""
import json
import sys
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde16 import verdict

ET = ZoneInfo("America/New_York")
COST = 0.32 / 3650
SW_L, SW_S = -0.766 / 3650, 0.251 / 3650


def load(path):
    d = pd.read_csv(path, usecols=["open_utc", "close"])
    d.index = pd.to_datetime(d.open_utc, utc=True)
    return d.close[~d.index.duplicated()].sort_index()


def px(c, ts):
    i = c.index.searchsorted(ts, side="right") - 1
    if i < 0 or ts - c.index[i] > pd.Timedelta(minutes=30):
        return None
    return float(c.iloc[i])


def et(d, hh, mm):
    return pd.Timestamp(datetime.combine(d, time(hh, mm), tzinfo=ET)).tz_convert("UTC")


def prev_bd(d):
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def next_bd(d):
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def swap(t0, t1, side, costs):
    if not costs:
        return 0.0
    s, d = 0.0, t0.tz_convert(ET).date()
    while True:
        roll = et(d, 17, 0)
        if roll > t1:
            break
        if roll > t0 and d.weekday() < 5:
            s += (SW_L if side > 0 else SW_S) * (3 if d.weekday() == 2 else 1)
        d += timedelta(days=1)
    return s


def trade(c, t0, t1, side, costs=True):
    a, b = px(c, t0), px(c, t1)
    if a is None or b is None:
        return None
    return (side * (b / a - 1) - (COST if costs else 0) + swap(t0, t1, side, costs)) * 100


def run(c, days, hyp, costs=True):
    out = []
    for d in days:
        if hyp == "A":
            r = trade(c, et(prev_bd(d), 13, 55), et(d, 13, 55), 1, costs)
        elif hyp == "B":
            a, b = px(c, et(d, 13, 55)), px(c, et(d, 14, 45))
            if a is None or b is None or a == b:
                continue
            r = trade(c, et(d, 14, 45), et(next_bd(d), 14, 45), 1 if b > a else -1, costs)
        else:
            mon = d - timedelta(days=d.weekday())
            if mon == d:
                continue
            r = trade(c, et(mon, 9, 30), et(d, 13, 55), 1, costs)
        if r is not None:
            out.append((d, r))
    return out


def split3(rows):
    y = lambda a, b: [r for d, r in rows if a <= d.year <= b]
    return {"ontwikkeling": summ(y(2003, 2014)), "validatie": summ(y(2015, 2019)), "test": summ(y(2020, 2024))}


def main(gold, silver):
    req = teller.register("ronde37_fomc", 3, "2026-12-20")
    fomc = [date.fromisoformat(x) for x in json.load(open("research/data/fomc_verklaringsdagen.json"))]
    g, s = load(gold), load(silver)
    g = g[g.index < pd.Timestamp("2024-12-01", tz="UTC")]
    s = s[s.index < pd.Timestamp("2024-12-01", tz="UTC")]
    fd = [d for d in fomc if d.year <= 2024]
    fset = set(fd)
    res = {"vereiste_t": round(req, 2), "n_vergaderingen_2003_2024": len(fd)}
    for h, name in (("A", "H37A_pre_fomc_drift"), ("B", "H37B_na_fomc_doorloop"), ("C", "H37C_fomc_week")):
        rows = run(g, fd, h)
        sp = split3(rows)
        a, b = verdict(sp, req)
        zil = summ([r for _, r in run(s, [d for d in fd if d.year >= 2011], h, costs=False)])
        # vergelijking: zelfde weekdag in weken zonder FOMC
        wd = sorted({d.weekday() for d in fd})
        base_days = [d.date() for d in pd.bdate_range("2003-06-01", "2024-11-25")
                     if d.weekday() in wd and not any(abs((d.date() - f).days) <= 6 for f in fset)]
        base = summ([r for _, r in run(g, base_days, h)])
        res[name] = {**sp, "zilver_bruto": zil, "route_A": a, "route_B": b, "vergelijking_andere_weken": base,
                     "geslaagd": bool((a or b) and zil.get("gem_pct", -1) > 0)}
    open("research/data/ronde37_uitslag.json", "w").write(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
