"""Ronde 24 — historische situatietoets vóór AI-instappen (vooraf vastgelegd: research/prereg_ronde24_situatiefilter.md).

Gebruik: python -m research.ronde24_situatiefilter <goud_M1.csv> <zilver_M1.csv>
Schrijft research/data/situatie_tabel.json (alleen 2003–2019) en research/data/ronde24_uitslag.json.
"""
from __future__ import annotations

import bisect
import json
import math
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from research import teller
from research.edge_scan8 import clean
from research.owner_s1dip import load
from research.ronde19 import COST_F, bars
from research.ronde23_regelboek import candles
from strategy.ai_trader import _levels, _movement, opportunities
from strategy.marktstructuur import summary
from strategy.situatiefilter import situation

STOP, TP_X, MAX_BARS = 0.005, 2.0, 5 * 96
OUT = Path(__file__).with_name("data")


def moments(m):
    """Per M15-open: tijd, OHLC-arrays en de situatie voor BUY en SELL (+ aantal kansen)."""
    m15, h1 = candles(bars(m, "15min")), candles(bars(m, "1h"))
    h1_open = [c.open_utc for c in h1]
    T, sb, ss, kb, ks = [], [], [], [], []
    for i in range(130, len(m15)):
        c = m15[i]
        j = bisect.bisect_right(h1_open, c.open_utc - timedelta(hours=1))
        if j < 130:
            k = {"koop": [], "verkoop": []}
        else:
            hh = h1[j - 120:j]
            tick = SimpleNamespace(bid=c.open - 0.1, ask=c.open + 0.1)
            k = opportunities(summary(None, m15[i - 120:i], hh), _levels(hh, tick), _movement(hh, tick))
        T.append(c.open_utc)
        sb.append(situation("BUY", k))
        ss.append(situation("SELL", k))
        kb.append(len(k["koop"]))
        ks.append(len(k["verkoop"]))
    arr = lambda a: np.array([getattr(x, a) for x in m15[130:]])
    return {"t": T, "o": arr("open"), "h": arr("high"), "l": arr("low"), "c": arr("close"),
            "sit": {"BUY": sb, "SELL": ss}, "kb": np.array(kb), "ks": np.array(ks)}


def outcomes(d, costs=True):
    """R en uitstap-index van een hypothetische trade op elk moment, per richting."""
    o, h, l, c = d["o"], d["h"], d["l"], d["c"]
    n = len(o)
    res = {}
    for side, sg in (("BUY", 1), ("SELL", -1)):
        R = np.full(n, np.nan)
        X = np.zeros(n, dtype=int)
        for i in range(n):
            e = o[i]
            dist = e * STOP
            sl, tp = e - sg * dist, e + sg * dist * TP_X
            hi, lo = h[i:i + MAX_BARS], l[i:i + MAX_BARS]
            stop_hit = lo <= sl if sg > 0 else hi >= sl
            tp_hit = hi >= tp if sg > 0 else lo <= tp
            a = np.argmax(stop_hit) if stop_hit.any() else len(hi)
            b = np.argmax(tp_hit) if tp_hit.any() else len(hi)
            if a <= b and a < len(hi):
                x, k = sl, a
            elif b < len(hi):
                x, k = tp, b
            else:
                k = len(hi) - 1
                x = c[i + k]
            r = sg * (x / e - 1) - (COST_F if costs else 0.0)
            R[i], X[i] = r / STOP, i + k
        res[side] = (R, X)
    return res


def tstat(x):
    x = np.asarray(x, float)
    if len(x) < 2 or x.std(ddof=1) == 0:
        return 0.0
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def build_table(d, out, idx):
    """Per situatie: n, gem R, t op niet-overlappende trades, alleen momenten in idx (2003–2019)."""
    rows = {}
    for side in ("BUY", "SELL"):
        R, X = out[side]
        nxt: dict = {}
        acc: dict = {}
        for i in idx:
            s = d["sit"][side][i]
            if i < nxt.get(s, -1) or np.isnan(R[i]):
                continue
            acc.setdefault(s, []).append(R[i])
            nxt[s] = X[i] + 1
        for s, v in acc.items():
            rows[s] = {"n": len(v), "gem_r": round(float(np.mean(v)), 4), "t": round(tstat(v), 2)}
    return {"bron": "goud 2003-2019, stop 0,5% doel 2x, kosten 0,32/3650", "situaties": rows}


def run_filter(d, out, idx, mode, table):
    """Eén trade tegelijk over de momenten idx; richting volgens het filter (of de meeste kansen bij mode None)."""
    rs, busy = [], -1
    for i in idx:
        if i <= busy:
            continue
        if mode is None:
            side = "BUY" if d["kb"][i] > d["ks"][i] else "SELL" if d["ks"][i] > d["kb"][i] else None
        else:
            ok = {}
            for s in ("BUY", "SELL"):
                allowed, info = _verdict_sit(d["sit"][s][i], mode, table)
                if allowed:
                    ok[s] = info.get("gem_r") if info.get("gem_r") is not None else -9
            side = max(ok, key=ok.get) if ok else None
            if mode == "F2" and side is not None:          # F2 is een veto: richting blijft die met de meeste kansen
                pref = "BUY" if d["kb"][i] > d["ks"][i] else "SELL" if d["ks"][i] > d["kb"][i] else None
                side = pref if pref in ok else None
        if side is None:
            continue
        R, X = out[side]
        if np.isnan(R[i]):
            continue
        rs.append(R[i])
        busy = X[i]
    return rs


def _verdict_sit(sit, mode, table):
    row = (table.get("situaties") or {}).get(sit) or {"n": 0}
    n, m, t = row.get("n", 0), row.get("gem_r"), row.get("t")
    if mode == "F1":
        return bool(n >= 200 and m is not None and m > 0 and (t or 0) >= 1.0), row
    return (not (n >= 200 and t is not None and t <= -2.0)), row


def summ(rs):
    rs = np.asarray(rs, float)
    return {"n": int(len(rs)), "gem_r": round(float(rs.mean()), 4) if len(rs) else None, "t": round(tstat(rs), 2)}


def main(gold, silver):
    req = teller.register("ronde24_situatiefilter", 2, "2026-12-16")
    g = moments(load(gold, end="2024-12-01"))
    print("goud-momenten", len(g["t"]), flush=True)
    og = outcomes(g)
    years = np.array([t.year for t in g["t"]])
    train = np.nonzero(years <= 2019)[0]
    test = np.nonzero(years >= 2020)[0]
    table = build_table(g, og, train)
    OUT.mkdir(exist_ok=True)
    (OUT / "situatie_tabel.json").write_text(json.dumps(table, indent=1, ensure_ascii=False))
    s = moments(clean(load(silver, start="2019-06-01", end="2024-12-01")))
    os_ = outcomes(s, costs=False)
    s_test = np.nonzero(np.array([t.year for t in s["t"]]) >= 2020)[0]
    res = {"vereiste_t_teller": round(req, 2), "situaties_in_tabel": len(table["situaties"]),
           "met_n200": sum(1 for v in table["situaties"].values() if v["n"] >= 200),
           "zonder_filter_test": summ(run_filter(g, og, test, None, table))}
    for mode in ("F1", "F2"):
        r_test = summ(run_filter(g, og, test, mode, table))
        r_train = summ(run_filter(g, og, train, mode, table))
        zil = summ(run_filter(s, os_, s_test, mode, table))
        base = res["zonder_filter_test"]
        ok = bool(r_test["n"] and r_test["gem_r"] > 0 and r_test["t"] >= 2.0
                  and (base["gem_r"] is None or r_test["gem_r"] > base["gem_r"]) and (zil["gem_r"] or -1) > 0)
        res[mode] = {"ontwikkeling_2003_2019": r_train, "test_2020_2024": r_test, "zilver_2020_2024_bruto": zil,
                     "geslaagd": ok}
        print(mode, res[mode], flush=True)
    res["actief"] = "F1" if res["F1"]["geslaagd"] else "F2" if res["F2"]["geslaagd"] else "informatief"
    (OUT / "ronde24_uitslag.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("zonder filter (test):", res["zonder_filter_test"], "| actief:", res["actief"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
