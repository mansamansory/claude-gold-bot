"""AI-filter (models/s1_ai_filter.json) buiten-steekproef op 2004 t/m mei 2016 — VOORAF vastgelegd 06-12-2026.

Het geëxporteerde model is getraind op Pepperstone-data vanaf juni 2016. Forex Tester M1 2004-01 t/m 2016-05 is voor
dit model dus volledig nieuw. H4/D1 worden uit de M1-bid-data gebouwd op servertijd (NY+7), kenmerken exact als in
research/s1_ai_filter.py (zelfde build-code, alleen zonder de datumgrens 2016-06).
Maatstaven (beide gerapporteerd; criterium op de eerste):
  1. S1-blokrendement (H4-bar 17:00 NY, kosten 0,32/3650 relatief): gem 'meedoen' − gem 'overslaan', t ≥ 2,0
     (Welch), én verschil positief in ≥ 8 van de 13 jaren → AI voegt buiten-steekproef iets toe.
  2. Exacte S1-regel (research/s1_long.py, R): gem R meedoen vs overslaan (beschrijvend).
Gebruik: python -m research.ai_long <ft_XAUUSD_M1.csv>
"""
from __future__ import annotations

import inspect
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import research.s1_ai_filter as saf
from research.owner_s1dip import load as load_srv
from research.s1_long import s1
from strategy import ai_observer


def bars(m_srv: pd.DataFrame, rule: str, out: str):
    b = m_srv.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    utc = (b.index - pd.Timedelta(hours=7)).tz_localize("America/New_York", ambiguous="NaT",
                                                           nonexistent="shift_forward").tz_convert("UTC")
    b = b.set_axis(utc)
    b = b[b.index.notna()]
    b.index.name = "open_utc"
    b.to_csv(out)
    return out


def main(a):
    m = load_srv(a[0], start="2003-01-01", end="2016-06-01")
    h4 = bars(m, "4h", "/tmp/ai_h4.csv")
    d1 = bars(m, "1D", "/tmp/ai_d1.csv")
    src = inspect.getsource(saf.build).replace('h4 = h4[h4.index >= "2016-06-01"]', 'pass')
    ns = dict(saf.__dict__)
    exec(src, ns)
    g = ns["build"](h4, d1, lambda px: 0.32 / 3650.0)
    g = g[(g.index >= "2004-01-01") & (g.index < "2016-06-01")]
    spec = ai_observer.load()
    p = np.array([ai_observer.predict(spec, r) for r in g[saf.FEATS].to_dict("records")])
    g = g.assign(p=p, meedoen=p >= spec["drempel"])
    a_, b_ = g.ret[g.meedoen], g.ret[~g.meedoen]
    diff = a_.mean() - b_.mean()
    t = diff / math.sqrt(a_.var(ddof=1) / len(a_) + b_.var(ddof=1) / len(b_))
    yrs = {int(y): round(float(x.ret[x.meedoen].mean() - x.ret[~x.meedoen].mean()) * 100, 4)
           for y, x in g.groupby(g.index.year)}
    rr = s1(m)
    j = pd.concat([rr.rename("R"), g.meedoen], axis=1, join="inner")
    res = {"dagen": int(len(g)), "meedoen_pct": round(float(g.meedoen.mean() * 100), 1),
           "blok_meedoen_gem_pct": round(float(a_.mean() * 100), 4), "blok_overslaan_gem_pct": round(float(b_.mean() * 100), 4),
           "verschil_t": round(float(t), 2), "jaren_verschil_pct": yrs,
           "jaren_positief": int(sum(v > 0 for v in yrs.values())),
           "s1_regel_R_meedoen": round(float(j.R[j.meedoen].mean()), 4),
           "s1_regel_R_overslaan": round(float(j.R[~j.meedoen].mean()), 4)}
    res["geslaagd"] = bool(t >= 2.0 and res["jaren_positief"] >= 8)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/ai_long.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
