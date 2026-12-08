"""Ronde V (eigen bouw) — VOORAF vastgelegd 08-12-2026, vóór de eerste run. Opdracht eigenaar: 'probeer zelf een
werkende strategie te bouwen'.

Methode (zoeken alleen op ontwikkeling, daarna één keer toetsen op ongeziene data):
1. Zoekruimte (1.536 regels), alles op H1-candles uit M1, servertijd (NY + 7 u):
   instapuur u ∈ 0..23 (instap op de OPEN van dat uur) × vasthouden k ∈ {1, 3, 6, 12} uur (uit op de open k uur later)
   × richting {LONG, SHORT} × filter {geen, ma, di, wo, do, vr, vorige 24 u omhoog, vorige 24 u omlaag}.
   Alleen handelsdagen ma-vr; ligt de uitstap in de dagpauze of het weekend → die dag overslaan.
   Resultaat per trade in % van de prijs, na kosten (0,32/3650) en swap als de rollover (00:00 server) erin valt
   (long −0,766 / short +0,251 per 3650; woensdag 3×).
2. Selectie: alleen ontwikkeling 2003-2014. Score = t-waarde. De 5 regels met de hoogste t worden gekozen, met de eis
   dat ze onderling verschillen (niet hetzelfde uur + dezelfde richting).
3. Toets op ongeziene data, per gekozen regel: validatie 2015-19 gem > 0, test 2020-24 gem > 0, validatie+test samen
   t ≥ 2,58 (Bonferroni over de 5 gekozen), zilver (opgeschoond, 2003-24) gem > 0. Pas dan KANDIDAAT.
   In de teller tellen deze 5 mee; de zoektocht over 1.536 regels wordt vermeld (de ontwikkel-t is daardoor
   NIET bruikbaar als bewijs — alleen de uitslag op 2015-24 telt).
Gebruik: python -m research.own_build_v <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
"""
from __future__ import annotations

import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan8 import clean
from research.owner_s1dip import load

COST_F, SWL, SWS = 0.32 / 3650, -0.766 / 3650, 0.251 / 3650
HOURS, HOLDS = range(24), (1, 3, 6, 12)
FILTERS = ("geen", "ma", "di", "wo", "do", "vr", "vorige24_op", "vorige24_neer")


def hourly(m: pd.DataFrame) -> pd.DataFrame:
    h = m.resample("1h").agg({"open": "first", "close": "last"}).dropna()
    return h


def trades(h: pd.DataFrame, u: int, k: int, side: int, flt: str) -> pd.Series:
    o = h.open
    t_in = o.index[o.index.hour == u]
    t_out = t_in + pd.Timedelta(hours=k)
    ok = t_in.weekday < 5
    t_in, t_out = t_in[ok], t_out[ok]
    has = t_out.isin(o.index)
    t_in, t_out = t_in[has], t_out[has]
    e, x = o.reindex(t_in).to_numpy(), o.reindex(t_out).to_numpy()
    prev = o.reindex(t_in - pd.Timedelta(hours=24)).to_numpy()
    wd = t_in.weekday
    keep = np.ones(len(t_in), bool)
    if flt in ("ma", "di", "wo", "do", "vr"):
        keep &= wd == ("ma", "di", "wo", "do", "vr").index(flt)
    elif flt == "vorige24_op":
        keep &= e > prev
    elif flt == "vorige24_neer":
        keep &= e < prev
    crosses = t_out.normalize() > t_in.normalize()            # rollover 00:00 server erin
    sw = np.where(crosses, np.where(t_out.weekday == 3, 3, 1), 0) * (SWL if side == 1 else SWS)
    r = (side * (x - e) / e - COST_F + sw) * 100
    s = pd.Series(r, index=t_in)[keep]
    return s.dropna()


def tstat(r: pd.Series) -> float:
    return float(r.mean() / r.std(ddof=1) * math.sqrt(len(r))) if len(r) > 30 and r.std(ddof=1) > 0 else 0.0


def st(r: pd.Series) -> dict:
    if len(r) < 2:
        return {"n": int(len(r))}
    return {"n": int(len(r)), "gem_pct": round(float(r.mean()), 4), "t": round(tstat(r), 2),
            "positief_pct": round(float((r > 0).mean() * 100), 1)}


def main(gold, silver):
    req = teller.register("ronde V (eigen bouw, 5 gekozen uit 1.536) 08-12", 5, "2026-12-08")
    g = hourly(load(gold, end="2025-01-01"))
    s = hourly(clean(load(silver, end="2025-01-01")))
    rows = []
    for u, k, side, flt in itertools.product(HOURS, HOLDS, (1, -1), FILTERS):
        r = trades(g, u, k, side, flt)
        dev = r[r.index.year <= 2014]
        rows.append((tstat(dev), u, k, side, flt, float(dev.mean()) if len(dev) else 0.0, len(dev)))
    rows.sort(reverse=True)
    chosen, seen = [], set()
    for row in rows:
        if (row[1], row[3]) in seen:
            continue
        seen.add((row[1], row[3]))
        chosen.append(row)
        if len(chosen) == 5:
            break
    res = {"zoekruimte": len(rows), "top10_ontwikkeling": [
        {"t": round(r[0], 2), "uur": r[1], "vasthouden": r[2], "richting": "LONG" if r[3] == 1 else "SHORT", "filter": r[4],
         "gem_pct": round(r[5], 4), "n": r[6]} for r in rows[:10]], "gekozen": []}
    for t_dev, u, k, side, flt, _, _ in chosen:
        r = trades(g, u, k, side, flt)
        val, tst = r[(r.index.year >= 2015) & (r.index.year <= 2019)], r[(r.index.year >= 2020) & (r.index.year <= 2024)]
        oos = pd.concat([val, tst])
        zs = trades(s, u, k, side, flt)
        item = {"regel": f"{'LONG' if side == 1 else 'SHORT'} {u:02d}:00 server, {k} u, filter {flt}",
                "ontwikkeling": st(r[r.index.year <= 2014]), "validatie": st(val), "test": st(tst),
                "ongezien_samen": st(oos), "zilver": st(zs)}
        item["geslaagd"] = bool(val.mean() > 0 and tst.mean() > 0 and tstat(oos) >= 2.58 and zs.mean() > 0)
        res["gekozen"].append(item)
        print(json.dumps(item), flush=True)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/own_build_v.json").write_text(json.dumps(res, indent=1))
    print("top10", json.dumps(res["top10_ontwikkeling"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
