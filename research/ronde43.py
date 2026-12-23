"""Ronde 43 — H43A Azië koopt westerse daling, H43B weekomkeer, H43C slotlocatie-doorloop.
Regels: research/prereg_ronde43.md (vastgelegd vóór de run). BACKTEST, geen orders.
Gebruik: python -m research.ronde43 <goud_M1.csv> <zilver_M1.csv>"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from research.teller import register

NY = ZoneInfo("America/New_York")
COST = 0.32 / 3650
SW = {1: -0.766 / 3650, -1: 0.251 / 3650}
TOL = np.timedelta64(10, "m")
OUT = Path(__file__).resolve().parent / "data" / "ronde43_uitslag.json"
PER = {"ontw": ("2003", "2015"), "val": ("2015", "2020"), "test": ("2020", "2024-12"),
       "tm2020": ("2003", "2021"), "v2021": ("2021", "2024-12"), "kluis": ("2024-12", "2027"),
       "zilver": ("2011", "2024-12")}


def load(path: str, silver: bool = False) -> pd.DataFrame:
    d = pd.read_csv(path, usecols=["open_utc", "open", "high", "low", "close"])
    d.index = pd.to_datetime(d.pop("open_utc"), utc=True)
    if silver:  # opgeschoond zoals zilver_schoon: vanaf 2011, spikes > 5% van de 24-uursmediaan weg
        d = d[d.index >= "2011-01-01"]
        med = d.close.rolling(1440, min_periods=60, center=True).median()
        bad = ((d.high / med - 1).abs() > 0.05) | ((d.low / med - 1).abs() > 0.05)
        d = d[~bad]
    return d


class Px:
    def __init__(self, d: pd.DataFrame):
        self.t = d.index.values.astype("datetime64[ns]")
        self.o = d.open.to_numpy(float)
        self.gaps = 0

    def at(self, local: datetime) -> float | None:
        ts = np.datetime64(local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None), "ns")
        i = np.searchsorted(self.t, ts)
        if i >= len(self.t) or self.t[i] - ts > TOL:
            self.gaps += 1
            return None
        return float(self.o[i])


def ny(d: date, hh: int, mm: int = 0) -> datetime:
    return datetime.combine(d, time(hh, mm), tzinfo=NY)


def daily(d: pd.DataFrame) -> pd.DataFrame:
    loc = d.index.tz_convert(NY)
    lab = (loc + pd.Timedelta(hours=7)).date  # handelsdag die om 17:00 NY eindigt
    g = d.groupby(lab).agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"),
                           n=("open", "size"))
    g = g[g.n >= 300]
    g.index = pd.to_datetime(g.index)
    pc = g.c.shift()
    tr = pd.concat([g.h - g.l, (g.h - pc).abs(), (g.l - pc).abs()], axis=1).max(axis=1)
    g["atr_prev"] = tr.rolling(14).mean().shift()  # alleen voorgaande dagen
    return g


def h43a(d, P, info=False):
    g = daily(d)
    T = []
    for day, row in g.iterrows():
        if day.dayofweek > 3 or not np.isfinite(row.atr_prev):
            continue
        dd = day.date()
        a, b = P.at(ny(dd, 8)), P.at(ny(dd, 16, 55))
        if a is None or b is None:
            continue
        if not info and b - a > -0.75 * row.atr_prev:
            continue
        e, x = P.at(ny(dd, 19)), P.at(ny(dd + timedelta(days=1), 3))
        if e is None or x is None:
            continue
        T.append((day, x / e - 1 - COST))
    return T


def h43b(d, P):
    T = []
    loc = d.index.tz_convert(NY)
    fr = sorted(set(loc[loc.dayofweek == 4].date))
    closes = []
    for f in fr:
        p = P.at(ny(f, 16, 55))
        closes.append((f, p))
    closes = [(f, p) for f, p in closes if p is not None]
    r = np.diff(np.log([p for _, p in closes]))
    for k in range(52, len(r)):
        f = closes[k + 1][0]  # vrijdag waarop week k eindigt
        sd = r[k - 52:k].std()
        z = r[k] / sd if sd > 0 else 0
        if abs(z) < 1.5:
            continue
        dr = 1 if z <= -1.5 else -1
        mon = f + timedelta(days=3)
        e, x = P.at(ny(mon, 2)), P.at(ny(mon + timedelta(days=4), 16))
        if e is None or x is None:
            continue
        T.append((pd.Timestamp(mon), dr * (x / e - 1) - COST + 6 * SW[dr]))
    return T


def h43c(d, P):
    g = daily(d)
    T = []
    for day, row in g.iterrows():
        rng = row.h - row.l
        if day.dayofweek > 3 or not np.isfinite(row.atr_prev) or rng < row.atr_prev or rng <= 0:
            continue
        loc = (row.c - row.l) / rng
        if 0.1 < loc < 0.9:
            continue
        dr = 1 if loc >= 0.9 else -1
        dd = day.date()
        e, x = P.at(ny(dd, 19)), P.at(ny(dd + timedelta(days=1), 16))
        if e is None or x is None:
            continue
        T.append((day, dr * (x / e - 1) - COST))
    return T


def st(T, k):
    a, b = PER[k]
    p = np.array([v for t, v in T if pd.Timestamp(a) <= t < pd.Timestamp(b)])
    if len(p) < 2:
        return {"n": int(len(p))}
    w, l_ = p[p > 0].sum(), -p[p < 0].sum()
    return {"n": int(len(p)), "gem_pct": round(100 * p.mean(), 4), "t": round(float(p.mean() / p.std(ddof=1) * len(p) ** .5), 2),
            "pf": round(float(w / l_), 2) if l_ > 0 else None, "win": round(100 * float((p > 0).mean()))}


def oordeel(q, zq, req):
    ok_n = all(q[k]["n"] >= 30 for k in ("ontw", "val", "test"))
    pf = (q["tm2020"].get("pf") or 0) >= 1.30 and (q["v2021"].get("pf") or 0) >= 1.30
    a = q["ontw"].get("t", -9) >= req
    b = q["ontw"].get("t", -9) >= 2.58 and q["val"].get("t", -9) >= 1.65 and q["test"].get("t", -9) >= 1.65
    zil = zq.get("gem_pct", -1) > 0
    return {"genoeg_n": bool(ok_n), "pf_beide": bool(pf), "route_A": bool(a), "route_B": bool(b), "zilver_pos": bool(zil),
            "geslaagd": bool(ok_n and pf and (a or b) and zil)}


def main(gp, sp):
    req = register("ronde43", 3, "2026-12-23")
    G, S = load(gp), load(sp, silver=True)
    PG, PS = Px(G), Px(S)
    res = {"vereiste_t": round(req, 2), "data_goud": [str(G.index[0]), str(G.index[-1])]}
    for name, fn in (("H43A_azie_koopt_daling", h43a), ("H43B_weekomkeer", h43b), ("H43C_slotlocatie", h43c)):
        PG.gaps = PS.gaps = 0
        T, Z = fn(G, PG), fn(S, PS)
        q = {k: st(T, k) for k in PER if k not in ("kluis", "zilver")}
        zq = st(Z, "zilver")
        o = oordeel(q, zq, req)
        if o["geslaagd"]:
            q["kluis"] = st(T, "kluis")
        res[name] = {"goud": q, "zilver_2011_24": zq, "oordeel": o, "overgeslagen_datagat_goud": PG.gaps,
                     "overgeslagen_datagat_zilver": PS.gaps}
        print(name, json.dumps(res[name], ensure_ascii=False))
    PG.gaps = 0
    T0 = h43a(G, PG, info=True)
    res["info_H43A_onvoorwaardelijk_19_03"] = {k: st(T0, k) for k in ("ontw", "val", "test")}
    print("info", res["info_H43A_onvoorwaardelijk_19_03"])
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
