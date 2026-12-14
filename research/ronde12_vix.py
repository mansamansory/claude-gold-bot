"""Ronde 12A — VIX-angstpieken en goud. Regels: research/prereg_ronde12_vix.md (gecommit vóór deze run).

    python -m research.ronde12_vix <goud_M1.csv> <zilver_M1.csv> <vix-daily.csv>
"""
from __future__ import annotations

import json
import sys

import pandas as pd

from research import teller
from research.edge_scan_s import COST_F, SWL, daily, evaluate, nights

NY = "America/New_York"


def prep(path):
    m = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    ny = m.index.tz_convert(NY)
    loc = pd.Series(ny.hour * 60 + ny.minute, index=m.index)
    day = pd.Series(ny.normalize().tz_localize(None), index=m.index)
    wd = ny.weekday
    cl = m.close[(loc <= 16 * 60 + 50) & (wd < 5)]
    slot = cl.groupby(day[cl.index]).last()                        # slot 16:50 NY per NY-handelsdag
    atr = daily(m)["atr"].shift(1)
    atr.index = atr.index.tz_localize(None) if atr.index.tz is not None else atr.index
    return m, slot, atr


def trades(m, slot, atr, vix, cond_down: bool | None):
    tdays = list(slot.index)
    pos = {d: i for i, d in enumerate(tdays)}
    out = []
    for d in tdays:
        i = pos[d]
        if i + 5 >= len(tdays) or i == 0:
            continue
        if vix is not None:
            if d not in vix.index or not vix[d]:
                continue
            if cond_down and not slot.iloc[i] < slot.iloc[i - 1]:
                continue
        t_in = pd.Timestamp(d, tz=NY) + pd.Timedelta(hours=18)
        j = m.index.searchsorted(t_in.tz_convert("UTC"))
        if j >= len(m):
            continue
        e, t0 = m.open.iloc[j], m.index[j]
        dx = tdays[i + 5]
        x = slot.iloc[i + 5]
        t1 = (pd.Timestamp(dx, tz=NY) + pd.Timedelta(hours=16, minutes=50)).tz_convert("UTC")
        a = atr.asof(pd.Timestamp(d)) if len(atr) else None
        if not a or a != a or t1 <= t0:
            continue
        pnl = x - e - COST_F * e + SWL * e * nights(t0, t1)
        out.append((t0, 1, pnl / a))
    return out


def run(gold, silver, vixp):
    v = pd.read_csv(vixp, parse_dates=["DATE"]).set_index("DATE").CLOSE
    trig = (v / v.shift(1) - 1) >= 0.20
    req = teller.register("ronde12A_vix", 2, "2026-12-14")
    rep = {"vereiste_t": round(req, 2), "aantal_triggers_2003_2026": int(trig["2003":].sum())}
    for name, path in (("goud", gold), ("zilver", silver)):
        m, slot, atr = prep(path)
        base = trades(m, slot, atr, None, None)
        rep[name] = {"V1_veilige_haven": evaluate(trades(m, slot, atr, trig, False), req),
                     "V2_liquidatie_herstel": evaluate(trades(m, slot, atr, trig, True), req),
                     "altijd_long_basis": evaluate(base, req)}
    return rep


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:4]), indent=1, default=str))
