"""Ronde 17 — goud/zilver-verhouding terugkeer, goudbeen (vooraf vastgelegd: research/prereg_ronde17.md)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import Px, summ, trade
from research.edge_scan8 import clean
from research.owner_s1dip import load
from research.ronde16 import verdict

T = pd.Timedelta


def closes(m):
    x = m.close[(m.index.hour < 23)]
    c = x.groupby(x.index.normalize()).last()
    return c[c.index.weekday < 5]


def signals(g, s):
    j = pd.concat([closes(g), closes(s)], axis=1, keys=["g", "s"]).dropna()
    lr = np.log(j.g / j.s)
    z = (lr - lr.rolling(60).mean().shift(1)) / lr.rolling(60).std().shift(1)
    out, i, idx = [], 61, j.index
    while i < len(idx) - 5:
        if z.iloc[i] > 2 or z.iloc[i] < -2:
            out.append((idx[i], idx[i + 5], -1 if z.iloc[i] > 2 else 1))
            i += 5
        else:
            i += 1
    return out


def main(gold, silver):
    req_t = teller.register("ronde17_ratio_terugkeer", 1, "2026-12-15")
    g = load(gold, end="2024-12-01")
    s = clean(load(silver, end="2024-12-01"))
    sig = signals(g, s)
    pg, ps = Px(g), Px(s)
    rows, sil = [], []
    for a, b, side in sig:
        r = trade(pg, a + T("23h"), b + T("23h"), side)
        if r is not None:
            rows.append((a, side, r))
        q = trade(ps, a + T("23h"), b + T("23h"), -side, costs=False)
        if q is not None:
            sil.append(q)
    sr = pd.Series([r for _, _, r in rows], index=pd.DatetimeIndex([a for a, _, _ in rows]))
    y = sr.index.year
    sp = {"ontwikkeling": summ(sr[y <= 2014]), "validatie": summ(sr[(y >= 2015) & (y <= 2019)]),
          "test": summ(sr[y >= 2020])}
    a, b = verdict(sp, req_t)
    res = {"vereiste_t": round(req_t, 2), "H17A": {**sp, "zilverbeen_bruto": summ(sil), "route_A": a, "route_B": b,
           "LONG": summ([r for _, sd, r in rows if sd == 1]), "SHORT": summ([r for _, sd, r in rows if sd == -1]),
           "geslaagd": bool((a or b) and summ(sil).get("gem_pct", -1) > 0)}}
    Path("research/data/ronde17_resultaat.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
