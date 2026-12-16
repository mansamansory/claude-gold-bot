"""Ronde 22 — daghandel (vooraf vastgelegd: research/prereg_ronde22_daghandel.md).

Eén trendpositie per handelsdag (NY 18:00→17:00), richting = D1-trend (slot > EMA20 > EMA50), stop 0,7%, meeloopstop
vanaf +1R op 1R afstand achter de beste koers, uit om 16:50 NY. Gebruik:
    python -m research.ronde22_daghandel <goud_M1.csv> <zilver_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.edge_scan8 import clean
from research.owner_s1dip import load
from research.ronde16 import verdict
from research.ronde19 import COST_F

STOP = 0.007
VARIANTS = {"H22A_open": ("18:05", None), "H22B_londen": ("03:00", None), "H22C_newyork": ("09:30", None),
            "H22D_londen_azie": ("03:00", "conf"), "H22E_newyork_nacht": ("09:30", "conf")}


def prep(m: pd.DataFrame) -> pd.DataFrame:
    idx = m.index if m.index.tz is not None else m.index.tz_localize("UTC")
    ny = idx.tz_convert("America/New_York")
    d = m.copy()
    d["ny"] = ny
    # handelsdag = NY-datum van de sluiting: minuten vanaf 17:00 NY tellen voor de volgende dag
    td = (ny + pd.Timedelta(hours=7)).normalize().tz_localize(None)
    d["td"] = td
    d["hm"] = ny.hour * 60 + ny.minute
    return d


def daily_trend(d: pd.DataFrame) -> pd.Series:
    """Trend per handelsdag, bepaald uit de GESLOTEN D1 van de vorige handelsdag."""
    c = d.groupby("td")["close"].last()
    c = c[c.index.dayofweek < 5]
    e20, e50 = c.ewm(span=20, adjust=False).mean(), c.ewm(span=50, adjust=False).mean()
    tr = np.where((c > e20) & (e20 > e50), 1, np.where((c < e20) & (e20 < e50), -1, 0))
    tr = pd.Series(tr, index=c.index)
    tr.iloc[:50] = 0
    return tr.shift(1).fillna(0).astype(int)          # gisteren gesloten → vandaag bruikbaar


def run(d: pd.DataFrame, entry: str, mode, costs=True) -> pd.Series:
    trend = daily_trend(d)
    eh, em = map(int, entry.split(":"))
    emin = eh * 60 + em
    exit_min = 16 * 60 + 50
    out = {}
    for td, g in d.groupby("td", sort=True):
        if td.dayofweek >= 5:
            continue
        side = trend.get(td, 0)
        if side == 0:
            continue
        hm = g["hm"].to_numpy()
        # minuten van de handelsdag in volgorde: avond (≥ 18:00) eerst, dan na middernacht
        order = np.where(hm >= 17 * 60, hm - 24 * 60, hm)
        o = np.argsort(order, kind="stable")
        g = g.iloc[o]
        ordm = order[o]
        target = emin - 24 * 60 if emin >= 17 * 60 else emin
        i0 = np.searchsorted(ordm, target)
        if i0 >= len(g) or ordm[i0] > target + 5:     # geen koers binnen 5 min na het instapmoment
            continue
        O, H, L = (g[k].to_numpy() for k in ("open", "high", "low"))
        if mode == "conf":
            first = O[0]
            if np.sign(O[i0] - first) != side:
                continue
        e = O[i0]
        dist = e * STOP
        iend = np.searchsorted(ordm, exit_min)
        if iend <= i0:
            continue
        hi, lo = H[i0:iend], L[i0:iend]
        if side > 0:
            best = np.maximum.accumulate(np.r_[e, hi[:-1]])       # beste koers t/m de vorige minuut
            stop = np.where(best - e >= dist, best - dist, e - dist)
            hit = np.nonzero(lo <= stop)[0]
        else:
            best = np.minimum.accumulate(np.r_[e, lo[:-1]])
            stop = np.where(e - best >= dist, best + dist, e + dist)
            hit = np.nonzero(hi >= stop)[0]
        if len(hit):
            k = hit[0]
            op = O[i0 + k]
            x = min(op, stop[k]) if side > 0 else max(op, stop[k])   # gat door de stop → slechtere open
        else:
            x = O[iend] if iend < len(O) else g["close"].to_numpy()[-1]
        r = side * (x / e - 1)
        if costs:
            r -= COST_F
        out[g.index[i0]] = r / STOP
    return pd.Series(out, dtype=float)


def splits(r):
    y = r.index.year
    return {"ontwikkeling": summ(r[y <= 2014]), "validatie": summ(r[(y >= 2015) & (y <= 2019)]),
            "test": summ(r[y >= 2020])}


def main(gold, silver):
    req = teller.register("ronde22_daghandel", 5, "2026-12-16")
    g = prep(load(gold, end="2024-12-01"))
    s = prep(clean(load(silver, end="2024-12-01")))
    res = {"vereiste_t": round(req, 2), "hypothesen": {}}
    for name, (entry, mode) in VARIANTS.items():
        r = run(g, entry, mode)
        sp = splits(r)
        a, b = verdict(sp, req)
        zs = summ(run(s, entry, mode, costs=False))
        res["hypothesen"][name] = {**sp, "zilver_bruto": zs, "route_A": a, "route_B": b,
                                   "geslaagd": bool((a or b) and zs.get("gem_pct", -1) > 0)}
        print(name, {k: (v.get("n"), v.get("t"), v.get("gem_pct")) for k, v in sp.items()}, "zilver", zs.get("gem_pct"),
              flush=True)
    best = max(res["hypothesen"], key=lambda k: res["hypothesen"][k]["ontwikkeling"].get("t", -99))
    res["keuze_bot_op_ontwikkeling"] = best
    res["geslaagd"] = [k for k, v in res["hypothesen"].items() if v["geslaagd"]]
    out = Path(__file__).with_name("data") / "ronde22_uitslag.json"
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("vereiste t", round(req, 2), "keuze (ontwikkeling):", best, "geslaagd:", res["geslaagd"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
