"""Ronde 28 — dollar-scalp (vooraf vastgelegd: research/prereg_ronde28_dollar_scalp.md).
Gebruik: python -m research.ronde28_dollar_scalp <goud_M1> <zilver_M1_schoon> <map met histdata_EURUSD_M1_*.csv>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde16 import verdict

GOLD_COST = 0.32 / 3650


def load(path):
    d = pd.read_csv(path, usecols=[0, 1, 2, 3, 4])
    d.columns = ["t", "o", "h", "l", "c"]
    d["t"] = pd.to_datetime(d["t"], utc=True).dt.floor("min")
    d = d.drop_duplicates("t").sort_values("t")
    return d[d.t < pd.Timestamp("2025-01-01", tz="UTC")].set_index("t")


def load_eur(folder):
    return pd.concat([load(f) for f in sorted(Path(folder).glob("histdata_EURUSD_M1_*.csv"))]).sort_index()


def aligned(metal, eur):
    j = metal.join(eur[["c"]].rename(columns={"c": "ec"}), how="inner")
    j["re"] = np.log(j.ec).diff()
    j["rg"] = np.log(j.c).diff()
    gap = j.index.to_series().diff() != pd.Timedelta(minutes=1)
    j.loc[gap.values, ["re", "rg"]] = np.nan
    j["se"] = j.re.rolling(1440, min_periods=600).std().shift(1)
    j["sg"] = j.rg.rolling(1440, min_periods=600).std().shift(1)
    return j


def pct(side, px, ex, cost):
    return (side * (ex - px) / px - cost) * 100


def h28a(j, cost):
    t = j.index
    mins = ((t - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(minutes=1)).to_numpy()
    o, c = j.o.to_numpy(), j.c.to_numpy()
    re, rg, se, sg = (j[k].to_numpy() for k in ("re", "rg", "se", "sg"))
    hour = t.hour.to_numpy()
    ok = (hour >= 7) & (hour < 20) & np.isfinite(se) & np.isfinite(sg) & np.isfinite(re) & np.isfinite(rg)
    buy = ok & (re > 2 * se) & (rg < 0.5 * sg)
    sell = ok & (re < -2 * se) & (rg > -0.5 * sg)
    idx = np.flatnonzero(buy | sell)
    out, free = [], 0
    for i in idx:
        if i < free:
            continue
        e, x = i + 1, i + 5
        if x >= len(t) or mins[x] - mins[e] != 4:
            continue
        side = 1 if buy[i] else -1
        out.append((t[e], side, pct(side, o[e], c[x], cost(o[e]))))
        free = x + 1
    return out


def h28b(j, cost):
    t = j.index
    mins = ((t - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(minutes=1)).to_numpy()
    o, h, l, c, ec = (j[k].to_numpy() for k in ("o", "h", "l", "c", "ec"))
    se = j.se.to_numpy()
    hour = t.hour.to_numpy()
    out, free = [], 0
    for i in range(30, len(t) - 61):
        if i < free or not 7 <= hour[i] < 20 or not np.isfinite(se[i]):
            continue
        if mins[i] - mins[i - 30] != 30 or mins[i] - mins[i - 5] != 5:
            continue
        de = np.log(ec[i] / ec[i - 30])
        dg = c[i] - c[i - 5]
        thr = 1.5 * se[i] * np.sqrt(30)
        side = 1 if (de > thr and dg < 0) else (-1 if (de < -thr and dg > 0) else 0)
        if not side:
            continue
        e = i + 1
        px = o[e]
        stop, tgt = px * (1 - side * 0.0025), px * (1 + side * 0.00375)
        last = e
        ex = None
        for k in range(e, min(e + 60, len(t))):
            if mins[k] - mins[e] > 59:
                break
            last = k
            if (side > 0 and l[k] <= stop) or (side < 0 and h[k] >= stop):
                ex = stop
                break
            if (side > 0 and h[k] >= tgt) or (side < 0 and l[k] <= tgt):
                ex = tgt
                break
        ex = c[last] if ex is None else ex
        out.append((t[e], side, pct(side, px, ex, cost(px))))
        free = last + 1
    return out


def pf(xs):
    xs = np.asarray(xs, float)
    w, lo = xs[xs > 0].sum(), -xs[xs < 0].sum()
    return round(float(w / lo), 3) if lo > 0 else None


def split(rows):
    s = pd.Series([r for _, _, r in rows], index=pd.DatetimeIndex([x for x, _, _ in rows]))
    y = s.index.year
    parts = {"ontwikkeling": s[y <= 2014], "validatie": s[(y >= 2015) & (y <= 2019)], "test": s[y >= 2020]}
    res = {k: summ(v) for k, v in parts.items()}
    res["pf_tm2020"] = pf(s[y <= 2020])
    res["pf_2021_2024"] = pf(s[y >= 2021])
    return res


def main(gold, silver, folder):
    req = teller.register("ronde28_dollar_scalp", 2, "2026-12-17")
    eur = load_eur(folder)
    jg = aligned(load(gold), eur)
    jz = aligned(load(silver), eur)
    res = {"vereiste_t": round(req, 2)}
    for name, fn in (("H28A_1min_scalp", h28a), ("H28B_dollartrend_terugval", h28b)):
        rows = fn(jg, lambda px: GOLD_COST)
        sp = split(rows)
        a, b = verdict(sp, req)
        z = summ([r for _, _, r in fn(jz, lambda px: 0.0)])
        ok = bool((a or b) and (sp["pf_tm2020"] or 0) >= 1.30 and (sp["pf_2021_2024"] or 0) >= 1.30
                  and z.get("gem_pct", -1) > 0)
        res[name] = {"goud": sp, "route_A": a, "route_B": b, "zilver_bruto": z, "geslaagd": ok,
                     "bruto_goud": summ([r + GOLD_COST * 100 for _, _, r in rows])}
        print(name, json.dumps(res[name], default=str), flush=True)
    Path("research/data/ronde28_uitslag.json").write_text(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:4]))
