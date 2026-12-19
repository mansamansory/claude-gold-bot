"""Ronde 32 — uitbouw methode eigenaar (vooraf vastgelegd: research/prereg_ronde32_methode_uitbouw.md).
Kern: H1 trendlijn langs stijgende bodems + supportgebied, alleen kopen, afwijzingscandle, doel 3R.
Gebruik: python -m research.ronde32_methode_uitbouw <goud_M1> <zilver_M1_schoon>"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde29_trendlijn import GOLD_COST, K, pf


def load(path):
    d = pd.read_csv(path, usecols=[0, 1, 2, 3, 4])
    d.columns = ["t", "o", "h", "l", "c"]
    d["t"] = pd.to_datetime(d["t"], utc=True)
    d = d.drop_duplicates("t").sort_values("t").set_index("t")
    agg = {"o": "first", "h": "max", "l": "min", "c": "last"}
    return d.resample("1h").agg(agg).dropna(), d.resample("15min").agg(agg).dropna()


def m15_sweep(m):
    """vlag per M15-candle: dubbele sweep in de 8 candles t/m deze."""
    o, h, l, c = (m[k].to_numpy() for k in "ohlc")
    rng = np.maximum(h - l, 1e-12)
    wick = (np.minimum(o, c) - l) / rng
    f = np.zeros(len(m), bool)
    for i in range(8, len(m)):
        a = i - 7
        mi = a + int(np.argmin(l[a:i + 1]))
        for q in range(mi + 2, i + 1):
            if l[mi] < l[q] < l[q - 1] and wick[q] >= 0.5:
                f[i] = True
                break
    return pd.Series(f, index=m.index)


def prep(b, m):
    o, h, l, c = (b[k].to_numpy() for k in "ohlc")
    n = len(b)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    ph, pl = np.zeros(n, bool), np.zeros(n, bool)
    for i in range(K, n - K):
        wh, wl = h[i - K:i + K + 1], l[i - K:i + K + 1]
        ph[i] = h[i] == wh.max() and (wh == h[i]).sum() == 1
        pl[i] = l[i] == wl.min() and (wl == l[i]).sum() == 1
    rng = np.maximum(h - l, 1e-12)
    sw = m15_sweep(m)
    # H1-candle die begint op T sluit op T+60; laatste M15 daarin begint op T+45
    swh = sw.reindex(b.index + pd.Timedelta(minutes=45)).fillna(False).to_numpy(bool)
    return dict(t=b.index, o=o, h=h, l=l, c=c, atr=atr, ph=ph, pl=pl, n=n,
                lower=(np.minimum(o, c) - l) / rng, pos=(c - l) / rng, sweep=swh)


def run(P, cost, I, SL, M, F):
    t, o, h, l, c, atr, n = P["t"], P["o"], P["h"], P["l"], P["c"], P["atr"], P["n"]
    out, lows, tops, setup, used, free = [], [], [], None, set(), 0
    for j in range(K, n - 4):
        p = j - K
        if P["pl"][p]:
            lows.append((p, l[p]))
        if P["ph"][p]:
            tops.append((p, h[p]))
        if len(lows) >= 2 and tops and (setup is None or setup[2] != lows[-1][0]):
            (p1, v1), (p2, v2) = lows[-2], lows[-1]
            setup = (p1, v1, p2, v2) if (v2 > v1 and tops[-1][1] > v2) else None
        if setup is None or j < free or setup[2] in used or not np.isfinite(atr[j]):
            continue
        p1, v1, p2, v2 = setup
        if j <= p2 + K:
            continue
        line = v1 + (v2 - v1) * (j - p1) / (p2 - p1)
        zone = v2 + 0.25 * (tops[-1][1] - v2)
        if c[j] < v2:
            used.add(p2)
            continue
        if not (l[j] <= max(zone, line) and c[j] > line and c[j] > v2):
            continue
        if not (P["pos"][j] >= 2 / 3 and P["lower"][j] >= 0.4):
            continue
        a = atr[j]
        if F == 1 and (v2 - v1) / (p2 - p1) < 0.05 * a:
            continue
        if F == 2 and not any(p2 - 240 <= tp < p2 and v2 - 0.25 * a <= tv <= zone + 0.25 * a for tp, tv in tops):
            continue
        if F == 3 and not P["sweep"][j]:
            continue
        stop = (v2 if SL == 0 else min(l[j], line)) - 0.1 * a
        if I == 0:
            e, px = j + 1, o[j + 1]
        else:
            trig, e = h[j] + 0.1 * a, None
            for k in range(j + 1, j + 4):
                if h[k] >= trig:
                    e, px = k, max(trig, o[k])
                    break
            if e is None:
                continue
        risk = px - stop
        if risk <= 0:
            continue
        used.add(p2)
        tgt, cur, ex = px + 3 * risk, stop, None
        last = min(e + 47, n - 1)
        for k in range(e, last + 1):
            if l[k] <= cur:
                ex = cur
                break
            if h[k] >= tgt:
                ex = tgt
                break
            if M >= 1 and h[k] >= px + risk:
                cur = max(cur, px)
            if M == 2 and h[k] >= px + 2 * risk:
                cur = max(cur, px + risk)
        ex = c[last] if ex is None else ex
        out.append((t[e], (ex / px - 1 - cost) * 100, k - e + 1))
        free = k + 1
    return out


def sel(rows, a, b):
    return [r for r in rows if pd.Timestamp(a, tz="UTC") <= r[0] < pd.Timestamp(b, tz="UTC")]


def main(gold, silver):
    grid = list(itertools.product([0, 1], [0, 1], [0, 1, 2], [0, 1, 2, 3]))
    req = teller.register("ronde32_methode_uitbouw", len(grid), "2026-12-19")
    gb, gm = load(gold)
    P = prep(gb, gm)
    table, allrows = [], {}
    for g in grid:
        rows = run(P, GOLD_COST, *g)
        allrows[g] = rows
        s = summ([r[1] for r in sel(rows, "2003-01-01", "2020-01-01")])
        table.append({"I": g[0], "SL": g[1], "M": g[2], "F": g[3], **s})
    ok = [x for x in table if x.get("n", 0) >= 150 and x.get("t") is not None]
    best = max(ok, key=lambda x: x["t"])
    g = (best["I"], best["SL"], best["M"], best["F"])
    print("GEKOZEN op 2003–2019:", json.dumps(best), flush=True)
    rows = allrows[g]
    ctl = summ([r[1] for r in sel(rows, "2020-01-01", "2025-01-01")])
    fin = sel(rows, "2025-01-01", "2027-01-01")
    fs = summ([r[1] for r in fin])
    hb = gb[gb.index >= pd.Timestamp("2025-01-01", tz="UTC")].c
    drift = float(hb.pct_change().mean() * 100)
    excess = summ([r[1] - drift * r[2] for r in fin])
    sb, sm = load(silver)
    sb, sm = sb[sb.index < pd.Timestamp("2025-01-01", tz="UTC")], sm[sm.index < pd.Timestamp("2025-01-01", tz="UTC")]
    z = summ([r[1] for r in run(prep(sb, sm), 0.0, *g)])
    checks = {
        "controle_2020_24": bool(ctl.get("gem_pct", -1) > 0 and (ctl.get("PF") or 0) >= 1.15),
        "eind_gem>0": bool(fs.get("gem_pct", -1) > 0),
        "eind_t>=1.65": bool((fs.get("t") or -9) >= 1.65),
        "eind_PF>=1.30": bool((fs.get("PF") or 0) >= 1.30),
        "boven_stijging": bool(excess.get("gem_pct", -1) > 0),
        "zilver_bruto>0": bool(z.get("gem_pct", -1) > 0),
    }
    res = {"vereiste_t_teller": round(req, 2), "gekozen": best, "controle_2020_2024": ctl,
           "pf_2020": pf([r[1] for r in sel(rows, "2020-01-01", "2021-01-01")]),
           "eindtoets_2025_2026": fs, "stijging_per_h1_pct": round(drift, 5), "eindtoets_boven_stijging": excess,
           "zilver_bruto_2011_2024": z, "checks": checks, "geslaagd": all(checks.values()),
           "top5": sorted(ok, key=lambda x: -x["t"])[:5], "alle_varianten_2003_2019": table}
    Path("research/data/ronde32_uitslag.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: v for k, v in res.items() if k != "alle_varianten_2003_2019"}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
