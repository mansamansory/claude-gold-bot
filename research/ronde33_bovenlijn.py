"""Ronde 33 — bovenlijn langs de toppen bovenop TL-koop v2 (prereg: research/prereg_ronde33_bovenlijn.md).
Gebruik: python -m research.ronde33_bovenlijn <goud_M1>"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde29_trendlijn import GOLD_COST
from research.ronde32_methode_uitbouw import load
from strategy.trendlijn import K, MAX_BARS, RR, TRIG_BARS, _atr


def scan_b(o, h, l, c, var):
    n = len(c)
    atr = _atr(h, l, c)
    ph, pl = [False] * n, [False] * n
    for i in range(K, n - K):
        wh, wl = h[i - K:i + K + 1], l[i - K:i + K + 1]
        ph[i] = h[i] == max(wh) and wh.count(h[i]) == 1
        pl[i] = l[i] == min(wl) and wl.count(l[i]) == 1
    trades, lows, tops, setup, used, free = [], [], [], None, set(), 0
    for j in range(K, n):
        p = j - K
        if pl[p]:
            lows.append((p, l[p]))
        if ph[p]:
            tops.append((p, h[p]))
        if len(lows) >= 2 and tops and (setup is None or setup[2] != lows[-1][0]):
            (p1, v1), (p2, v2) = lows[-2], lows[-1]
            setup = (p1, v1, p2, v2) if (v2 > v1 and tops[-1][1] > v2) else None
        if setup is None or j < free or setup[2] in used or not math.isfinite(atr[j]):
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
        rng = max(h[j] - l[j], 1e-12)
        if not ((c[j] - l[j]) / rng >= 2 / 3 and (min(o[j], c[j]) - l[j]) / rng >= 0.4):
            continue
        up = None
        if var:
            if len(tops) < 2 or tops[-1][1] <= tops[-2][1]:
                continue
            (q1, w1), (q2, w2) = tops[-2], tops[-1]
            sh = (w2 - w1) / (q2 - q1)
            up = lambda k, q1=q1, w1=w1, sh=sh: w1 + sh * (k - q1)
            if var == "B3" and sh < (v2 - v1) / (p2 - p1):
                continue
        a = atr[j]
        stop, trig, e = min(l[j], line) - 0.1 * a, h[j] + 0.1 * a, None
        for k in range(j + 1, min(j + 1 + TRIG_BARS, n)):
            if h[k] >= trig:
                e, px = k, max(trig, o[k])
                break
        if e is None:
            continue
        risk = px - stop
        if risk <= 0:
            continue
        if var == "B2" and up(e) - px < risk:
            continue
        used.add(p2)
        ex, last, k = None, min(e + MAX_BARS - 1, n - 1), e
        for k in range(e, last + 1):
            if l[k] <= stop:
                ex = stop
                break
            tg = up(k) if var == "B2" else px + RR * risk
            if h[k] >= tg:
                ex = max(tg, o[k]) if var == "B2" else tg
                break
        ex = c[last] if ex is None else ex
        trades.append((e, (ex / px - 1 - GOLD_COST) * 100))
        free = k + 1
    return trades


def main(gold):
    req = teller.register("ronde33_bovenlijn", 3, "2026-12-19")
    gb, _ = load(gold)
    arr = [gb[k].tolist() for k in "ohlc"]
    idx = gb.index
    per = {"2003_2019": ("2003-01-01", "2020-01-01"), "2020_2024": ("2020-01-01", "2025-01-01"),
           "2025_2026": ("2025-01-01", "2027-01-01")}
    res = {}
    for v in (None, "B1", "B2", "B3"):
        tr = scan_b(*arr, v)
        res[v or "basis"] = {k: summ([r for e, r in tr if pd.Timestamp(a, tz="UTC") <= idx[e] < pd.Timestamp(b, tz="UTC")])
                             for k, (a, b) in per.items()}
        print(v or "basis", json.dumps(res[v or "basis"]), flush=True)
    base = res["basis"]
    best = max(("B1", "B2", "B3"), key=lambda v: res[v]["2003_2019"].get("t") or -9)
    r = res[best]
    ok = bool((r["2003_2019"].get("t") or -9) > base["2003_2019"]["t"] and r["2003_2019"]["n"] >= 300
              and all((r[p].get("PF") or 0) > (base[p].get("PF") or 0) and (r[p].get("PF") or 0) >= 1.0
                      for p in ("2020_2024", "2025_2026")))
    out = {"vereiste_t_teller": round(req, 2), "uitslag": res, "gekozen": best, "verscherpt": ok}
    Path("research/data/ronde33_uitslag.json").write_text(json.dumps(out, indent=1))
    print("GEKOZEN", best, "VERSCHERPT" if ok else "NIET VERSCHERPT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
