"""Ronde 18 (vooraf vastgelegd: research/prereg_ronde18.md). Gebruik: python -m research.ronde18 <goud> <zilver>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.edge_scan8 import clean
from research.edge_scan_s import COST_F, SWL, SWS, nights
from research.owner_s1dip import load
from research.ronde16 import verdict

T = pd.Timedelta


def donchian(m):
    b = m.resample("15min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    O, H, L, C, idx = (b[k].to_numpy() for k in ("open", "high", "low", "close")), None, None, None, b.index
    O, H, L, C = O
    pc = np.r_[np.nan, C[:-1]]
    tr = np.maximum(H - L, np.maximum(np.abs(H - pc), np.abs(L - pc)))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    hh = pd.Series(H).rolling(20).max().shift(1).to_numpy()
    ll = pd.Series(L).rolling(20).min().shift(1).to_numpy()
    hh10 = pd.Series(H).rolling(10).max().shift(1).to_numpy()
    ll10 = pd.Series(L).rolling(10).min().shift(1).to_numpy()
    mins = idx.hour * 60 + idx.minute
    blocked = (mins >= 23 * 60 + 45) | (mins < 90)
    out, i, n = [], 25, len(C)
    while i < n - 2:
        side = 1 if C[i] > hh[i] else (-1 if C[i] < ll[i] else 0)
        if not side or blocked[i + 1] or np.isnan(atr[i]) or (idx[i + 1] - idx[i]) > T("1h"):
            i += 1
            continue
        e = O[i + 1]
        dist = 2 * atr[i]
        stop = e - side * dist
        j, x = i + 1, None
        lim = idx[i + 1] + T(days=5)
        while j < n:
            if (side == 1 and L[j] <= stop) or (side == -1 and H[j] >= stop):
                x = stop
                break
            if (side == 1 and C[j] < ll10[j]) or (side == -1 and C[j] > hh10[j]) or idx[j] >= lim:
                x = O[j + 1] if j + 1 < n else C[j]
                j = j + 1 if j + 1 < n else j
                break
            j += 1
        if x is None:
            break
        sw = (SWL if side == 1 else SWS) * e * nights(idx[i + 1], idx[min(j, n - 1)])
        out.append((idx[i + 1], side, (side * (x - e) - COST_F * e + sw) / dist))
        i = j + 1
    return out


def load_utc(path, start, end):
    d = pd.read_csv(path, usecols=["open_utc", "open"], parse_dates=["open_utc"])
    d = d.drop_duplicates("open_utc", keep="last").sort_values("open_utc")
    d = d[(d.open_utc >= pd.Timestamp(start, tz="UTC")) & (d.open_utc < pd.Timestamp(end, tz="UTC"))]
    return pd.Series(d.open.to_numpy(), index=d.open_utc.dt.tz_localize(None))


def at(s, t, tol=T("3min")):
    k = s.index.searchsorted(t)
    if k < len(s) and s.index[k] - t <= tol:
        return s.iloc[k]
    return None


def sge(s, costs=True, clean_jumps=False):
    out = []
    days = pd.DatetimeIndex(s.index.normalize().unique())
    for d in days[days.weekday < 5]:
        for a, b in (("1h45min", "2h30min"), ("5h45min", "6h30min")):
            p0, p1 = at(s, d + T(a)), at(s, d + T(b))
            if p0 is None or p1 is None:
                continue
            r = (p1 / p0 - 1) * 100
            if clean_jumps and abs(r) > 5:
                continue
            out.append((d, r - (COST_F * 100 if costs else 0)))
    return pd.Series([r for _, r in out], index=pd.DatetimeIndex([d for d, _ in out]))


def main(gold, silver):
    req_t = teller.register("ronde18_donchian_sge", 2, "2026-12-15")
    res = {"vereiste_t": round(req_t, 2)}
    g = load(gold, end="2024-12-01")
    s = clean(load(silver, end="2024-12-01"))
    tr = donchian(g)
    sr = pd.Series([r for _, _, r in tr], index=pd.DatetimeIndex([t for t, _, _ in tr]))
    y = sr.index.year
    sp = {"ontwikkeling": summ(sr[y <= 2014]), "validatie": summ(sr[(y >= 2015) & (y <= 2019)]), "test": summ(sr[y >= 2020])}
    a, b = verdict(sp, req_t)
    zs = donchian(s)
    zil = summ([r + COST_F * 0 for _, _, r in zs])
    res["H18A_donchian_M15"] = {**sp, "zilver_na_kosten_goudformule": zil, "route_A": a, "route_B": b,
                                "LONG": summ([r for _, sd, r in tr if sd == 1 and _.year <= 2024]),
                                "SHORT": summ([r for _, sd, r in tr if sd == -1 and _.year <= 2024]),
                                "geslaagd": bool((a or b) and zil.get("gem_pct", -1) > 0)}
    print("H18A klaar", flush=True)
    gu = load_utc(gold, "2010-01-01", "2024-12-01")
    su = load_utc(silver, "2016-05-01", "2024-12-01")
    x = sge(gu)
    post = x[x.index >= "2016-05-01"]
    y = post.index.year
    sp = {"ontwikkeling": summ(post[y <= 2019]), "validatie": summ(post[(y >= 2020) & (y <= 2021)]),
          "test": summ(post[y >= 2022])}
    a, b = verdict(sp, req_t)
    zil = summ(sge(su, costs=False, clean_jumps=True))
    res["H18B_SGE_veiling"] = {**sp, "zilver_bruto": zil, "route_A": a, "route_B": b,
                               "placebo_2010_2015_info": summ(x[x.index < "2016-04-01"]),
                               "geslaagd": bool((a or b) and zil.get("gem_pct", -1) > 0)}
    Path("research/data/ronde18_resultaat.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
