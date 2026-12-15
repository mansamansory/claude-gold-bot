"""Ronde 14 — echte instapvoorsprong (vooraf vastgelegd: research/prereg_ronde14_voorsprong.md, 15-12-2026).

Gebruik: python -m research.ronde14_voorsprong <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import run as run6
from research.edge_scan8 import clean
from research.edge_scan_s import COST_F, SWL, SWS, daily, evaluate, nights, st
from strategy.regime_r import regimes

NY = "America/New_York"
T = pd.Timedelta


def load_v(path, end="2024-12-01"):
    d = pd.read_csv(path, usecols=["open_utc", "open", "high", "low", "close", "tick_volume"], parse_dates=["open_utc"])
    d = d.drop_duplicates("open_utc", keep="last").sort_values("open_utc")
    d = d[d.open_utc < pd.Timestamp(end, tz="UTC")]
    srv = d.open_utc.dt.tz_convert(NY).dt.tz_localize(None) + T(hours=7)
    return d.set_index(srv)[["open", "high", "low", "close", "tick_volume"]]


def h1_regime(m):
    """Regime per M1-minuut op basis van de laatst AFGESLOTEN H1-candle."""
    h1 = m.close.resample("1h").last().dropna()

    class C:  # minimale Candle voor regimes()
        def __init__(self, c):
            self.close = c
    rg = pd.Series(regimes([C(x) for x in h1.to_numpy()]), index=h1.index + T("1h"))  # geldig na sluiten
    return rg.reindex(m.index, method="ffill").to_numpy()


# ---------------------------------------------------------------- H14A
def h14a(m):
    idx, O, H, L, C = m.index, m.open.to_numpy(), m.high.to_numpy(), m.low.to_numpy(), m.close.to_numpy()
    rg = h1_regime(m)
    mins = idx.hour * 60 + idx.minute
    ok = (idx.minute % 15 == 2) & (idx.weekday < 5) & ~((mins >= 23 * 60 + 45) | (mins < 90))
    cand = np.flatnonzero(ok)
    out, free = [], 0
    for i in cand:
        if i < free or rg[i] is None or (isinstance(rg[i], float) and np.isnan(rg[i])):
            continue
        side = int(rg[i])
        e = O[i]
        dist = 0.003 * e
        sl, tp = (e - dist, e + 1.5 * dist) if side == 1 else (e + dist, e - 1.5 * dist)
        end = min(np.searchsorted(idx.values, (idx[i] + T("24h")).to_datetime64()), len(O)) - 1
        if end <= i:
            continue
        hs, ls = H[i:end + 1], L[i:end + 1]
        if side == 1:
            hit_sl, hit_tp = ls <= sl, hs >= tp
        else:
            hit_sl, hit_tp = hs >= sl, ls <= tp
        a = np.argmax(hit_sl) if hit_sl.any() else 10 ** 9
        b = np.argmax(hit_tp) if hit_tp.any() else 10 ** 9
        if a == b == 10 ** 9:
            j, x = end, C[end]
        elif a <= b:
            j, x = i + a, sl
        else:
            j, x = i + b, tp
        sw = (SWL if side == 1 else SWS) * e * nights(idx[i], idx[j])
        out.append((idx[i], side, (side * (x - e) - COST_F * e + sw) / dist))
        free = j + 1
    return out


# ---------------------------------------------------------------- H14B
def sharpe(x):
    x = np.asarray(x, float)
    return float(x.mean() / x.std(ddof=1)) if len(x) > 2 and x.std(ddof=1) else 0.0


def h14b(m, costs=True):
    g = run6(m[["open", "high", "low", "close"]], costs=costs)["G1"]
    sig = g.rolling(26).std().shift(1)
    return g, sig


def h14b_eval(g, sig, ref):
    w = (ref / sig).clip(0.5, 2.0)
    s = (g * w).dropna()
    g = g.loc[s.index]
    out = {}
    for name, (y0, y1) in (("ontwikkeling", (2003, 2014)), ("validatie", (2015, 2019)), ("test", (2020, 2024))):
        a, b = g[(g.index.year >= y0) & (g.index.year <= y1)], s[(s.index.year >= y0) & (s.index.year <= y1)]
        out[name] = {"n": int(len(a)), "sharpe_gewoon": round(sharpe(a), 3), "sharpe_geschaald": round(sharpe(b), 3),
                     "gem_gewoon_pct": round(float(a.mean()), 4), "gem_geschaald_pct": round(float(b.mean()), 4)}
    return out


# ---------------------------------------------------------------- H14C
def h14c(m, d):
    out = []
    idx = m.index.values
    O, C = m.open.to_numpy(), m.close.to_numpy()
    for t in d.index[d.index.weekday == 0]:
        a = np.searchsorted(idx, np.datetime64(t))
        z = np.searchsorted(idx, np.datetime64(t + T("1D")))
        if z - a < 300:
            continue
        q = np.searchsorted(idx, idx[a] + np.timedelta64(15, "m"))
        atr = d.atr.shift(1).get(t, np.nan)
        f = np.searchsorted(idx, np.datetime64(t - T(days=3) + T("21h")))
        if q >= z or np.isnan(atr) or f >= len(idx) or idx[f] > np.datetime64(t - T(days=3) + T("21h15min")):
            continue
        e, x = O[q], C[z - 1]
        r = (-(x - e) - COST_F * e) / atr
        out.append((t, -1 if e > O[f] else 0, r))
    up = [(t, -1, r) for t, s, r in out if s == -1]
    return up, [(t, -1, r) for t, s, r in out if s == 0]


# ---------------------------------------------------------------- H14D
def h14d(m, use_volume=True, costs=True):
    idx = m.index
    iv = idx.values
    mh, ml, mo = m.high.to_numpy(), m.low.to_numpy(), m.open.to_numpy()
    v = m.tick_volume.astype(float)
    roll60 = v.rolling("60min").sum().to_numpy()
    hv = v.resample("1h").sum()
    hv = hv[hv > 0]
    ref = hv.groupby(hv.index.hour).transform(lambda s: s.rolling(20, min_periods=10).median().shift(1))
    ref_by = {(t.normalize(), t.hour): r for t, r in ref.dropna().items()}
    d1 = m.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    d1 = d1[d1.index.weekday < 5]
    hi, lo = d1.high.to_numpy(), d1.low.to_numpy()
    out = []
    for i in range(2, len(d1)):
        day = d1.index[i]
        if not (hi[i - 1] < hi[i - 2] and lo[i - 1] > lo[i - 2]):
            continue
        a = np.searchsorted(iv, (day + T("1h30min")).to_datetime64())
        b = np.searchsorted(iv, (day + T("23h")).to_datetime64())
        if b - a < 60:
            continue
        up = np.nonzero(mh[a:b] >= hi[i - 1])[0]
        dn = np.nonzero(ml[a:b] <= lo[i - 1])[0]
        if not len(up) and not len(dn):
            continue
        side, j = (1, up[0]) if (len(up) and (not len(dn) or up[0] < dn[0])) else (-1, dn[0])
        k = a + j
        if use_volume:
            r = ref_by.get((idx[k].normalize(), idx[k].hour))
            if r is None or not r or roll60[k] < 1.5 * r:
                continue
        entry = hi[i - 1] if side == 1 else lo[i - 1]
        e = np.searchsorted(iv, (day + T("23h")).to_datetime64())
        if e >= len(iv) or iv[e] > (day + T("23h15min")).to_datetime64():
            continue
        ret = side * (mo[e] / entry - 1) * 100 - (COST_F * 100 if costs else 0)
        out.append((day, side, ret))
    return out


def volume_usable(m):
    per = m.tick_volume.groupby(m.index.normalize()).nunique()
    return float((per > 10).mean()) >= 0.5


# ---------------------------------------------------------------- H14E
def h14e(g, s):
    j = g[["open"]].join(s[["open"]], rsuffix="_s", how="inner")
    t = j.index
    sel = (t.minute == 0) & (t.hour >= 10) & (t.hour <= 23) & (t.weekday < 5)
    gi = pd.Series(j.open.to_numpy(), index=t)
    si = pd.Series(j.open_s.to_numpy(), index=t)
    pts = t[sel]

    def at(series, times):
        k = series.index.searchsorted(times)
        k = np.minimum(k, len(series) - 1)
        ok = (series.index[k] - times) <= T("2min")
        return np.where(ok, series.to_numpy()[k], np.nan)
    g0, g1, g2 = at(gi, pts - T("60min")), at(gi, pts), at(gi, pts + T("60min"))
    s0, s1 = at(si, pts - T("60min")), at(si, pts)
    dlt = pd.Series(np.log(s1 / s0) - np.log(g1 / g0), index=pts)
    sd = dlt.rolling(280, min_periods=200).std().shift(1).to_numpy()
    z = dlt.to_numpy() / sd
    out = []
    for k in range(len(pts)):
        if np.isnan(z[k]) or np.isnan(g2[k]) or abs(z[k]) <= 2:
            continue
        side = 1 if z[k] > 0 else -1
        out.append((pts[k], side, side * (g2[k] / g1[k] - 1) * 100 - COST_F * 100))
    return out


def route_b(r):
    o, v, t = r["ontwikkeling"], r["validatie"], r["test"]
    return bool(o.get("t", 0) >= 2.58 and v.get("t", 0) >= 1.65 and t.get("t", 0) >= 1.65)


def ev(tr, req_t):
    r = evaluate(tr, req_t)
    r["route_B_info"] = route_b(r)
    return r


def main(gold, silver):
    req_t = teller.register("ronde14_voorsprong", 5, "2026-12-15")
    g = load_v(gold)
    s = clean(load_v(silver))
    res = {"vereiste_t": round(req_t, 2)}

    r = ev(h14a(g), req_t)
    r["zilver_bruto"] = st([x[2] for x in h14a(s)])
    r["geslaagd"] = bool(r["geslaagd_goud"] and r["zilver_bruto"].get("gem_R", -1) > 0)
    res["H14A_AI_kernregel_mee_met_uurregime"] = r
    print("H14A klaar", flush=True)

    gg, sg = h14b(g)
    ref = float(sg[sg.index.year <= 2014].median())
    gs, ss = h14b(s, costs=False)
    refs = float(ss[ss.index.year <= 2014].median())
    r = {"goud": h14b_eval(gg, sg, ref), "zilver_bruto": h14b_eval(gs, ss, refs)}
    r["geslaagd"] = bool(all(r["goud"][p]["sharpe_geschaald"] > r["goud"][p]["sharpe_gewoon"]
                             for p in ("ontwikkeling", "validatie", "test"))
                         and sum(r["zilver_bruto"][p]["sharpe_geschaald"] - r["zilver_bruto"][p]["sharpe_gewoon"]
                                 for p in ("ontwikkeling", "validatie", "test")) > 0)
    res["H14B_G1_volatiliteitsgeschaald"] = r
    print("H14B klaar", flush=True)

    dg, ds = daily(g[["open", "high", "low", "close"]]), daily(s[["open", "high", "low", "close"]])
    up, rest = h14c(g, dg)
    r = ev(up, req_t)
    r["info_W3_na_weekenddaling"] = st([x[2] for x in rest if x[0].year <= 2024])
    r["info_W3_alles"] = st([x[2] for x in up + rest if x[0].year <= 2024])
    r["zilver"] = st([x[2] for x in h14c(s, ds)[0]])
    r["geslaagd"] = bool(r["geslaagd_goud"] and r["zilver"].get("gem_R", -1) > 0)
    res["H14C_W3_na_weekendstijging"] = r
    print("H14C klaar", flush=True)

    tr = h14d(g)
    r = ev(tr, req_t)
    r["info_zonder_volumefilter"] = evaluate(h14d(g, use_volume=False), req_t)
    if volume_usable(s):
        r["kruistoets"] = {"zilver_bruto_met_filter": st([x[2] for x in h14d(s, costs=False)])}
        kt = r["kruistoets"]["zilver_bruto_met_filter"].get("gem_R", -1) > 0
    else:
        dev = [x for x in tr if x[0].year <= 2014]
        r["kruistoets"] = {"zilver_volume_onbruikbaar": True, "LONG_ontw": st([x[2] for x in dev if x[1] == 1]),
                           "SHORT_ontw": st([x[2] for x in dev if x[1] == -1])}
        kt = r["kruistoets"]["LONG_ontw"].get("gem_R", -1) > 0 and r["kruistoets"]["SHORT_ontw"].get("gem_R", -1) > 0
    r["geslaagd"] = bool(r["geslaagd_goud"] and kt)
    res["H14D_binnendag_uitbraak_volume"] = r
    print("H14D klaar", flush=True)

    tr = h14e(g, s)
    r = ev(tr, req_t)
    dev = [x for x in tr if x[0].year <= 2014]
    r["kruistoets"] = {"LONG_ontw": st([x[2] for x in dev if x[1] == 1]), "SHORT_ontw": st([x[2] for x in dev if x[1] == -1])}
    r["geslaagd"] = bool(r["geslaagd_goud"] and r["kruistoets"]["LONG_ontw"].get("gem_R", -1) > 0
                         and r["kruistoets"]["SHORT_ontw"].get("gem_R", -1) > 0)
    res["H14E_goud_volgt_zilver"] = r

    Path("research/data/ronde14_resultaat.json").write_text(json.dumps(res, indent=1, default=str))
    for k, v in res.items():
        if k == "vereiste_t":
            print(k, v)
            continue
        keep = {x: v.get(x) for x in ("ontwikkeling", "validatie", "test", "geslaagd", "route_B_info", "goud") if x in v}
        print(k, json.dumps(keep, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
