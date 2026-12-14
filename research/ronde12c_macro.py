"""Ronde 12C — goud rond NFP en CPI. Regels: research/prereg_ronde12c_macro.md (gecommit vóór deze run).

    python -m research.ronde12c_macro <goud_M1.csv> <zilver_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from research import teller
from research.edge_scan_s import COST_F, daily, evaluate

NY = "America/New_York"
DATES = json.loads((Path(__file__).parent / "data" / "macro_dates.json").read_text())


def event_trades(m, atr, dates):
    idx, O = m.index, m.open.values
    out, skipped = [], 0
    for ds in dates:
        d = pd.Timestamp(ds).tz_localize(NY)
        t = [(d + pd.Timedelta(hours=h, minutes=mi)).tz_convert("UTC") for h, mi in ((8, 30), (8, 45), (11, 30))]
        ii = [idx.searchsorted(x) for x in t]
        if ii[-1] >= len(idx) or any(idx[i] - x > pd.Timedelta(minutes=3) for i, x in zip(ii, t)):
            skipped += 1
            continue
        p0, p1, p2 = O[ii[0]], O[ii[1]], O[ii[2]]
        if p1 == p0:
            continue
        side = 1 if p1 > p0 else -1
        a = atr.asof(pd.Timestamp(d.date()))
        if not a or a != a:
            continue
        out.append((idx[ii[1]], side, (side * (p2 - p1) - COST_F * p1) / a))
    return out, skipped


def run(gold, silver):
    req = teller.register("ronde12C_macro", 2, "2026-12-14")
    rep = {"vereiste_t": round(req, 2)}
    for name, path in (("goud", gold), ("zilver", silver)):
        m = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
        atr = daily(m)["atr"].shift(1)
        atr.index = atr.index.tz_localize(None) if atr.index.tz is not None else atr.index
        r = {}
        for k, key in (("E1_nfp_voortzetting", "nfp"), ("E2_cpi_voortzetting", "cpi")):
            tr, sk = event_trades(m, atr, DATES[key])
            r[k] = evaluate(tr, req)
            r[k]["overgeslagen_geen_data"] = sk
            r[k]["omkeer_ter_info"] = evaluate([(t, -s, -x - 2 * COST_F * 0) for t, s, x in tr], req)["ontwikkeling"]
        rep[name] = r
    return rep


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=1, default=str, ensure_ascii=False))
