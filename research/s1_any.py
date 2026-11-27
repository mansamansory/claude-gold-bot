"""S1-toets op willekeurige data (M1/H1/H4, eigen broker of extern): rendement van het blok 17:00-21:00 NY.

Doel: onafhankelijke bevestiging van kandidaat S1 (research/edge_scan.py) op data die het onderzoek niet heeft
gezien — andere bron (Dukascopy), andere periode (vóór 2016) of andere markt (zilver, platina).
Vooraf vastgelegd: LONG, blok 17:00-21:00 New Yorkse tijd, kosten 0,32 USD/oz bij 3.650 (meegeschaald met prijs).
Criterium bevestiging: gemiddelde na kosten > 0 in alle drie de chronologische delen (60/20/20) én t ≥ 2 over alles.
Gebruik: python -m research.s1_any <bestand.csv> [naam]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
COST_FRAC = 0.32 / 3650.0


def blocks(df: pd.DataFrame) -> pd.DataFrame:
    ny = df.index.tz_convert(NY)
    sel = (ny.hour >= 17) & (ny.hour < 21)
    b = df[sel].copy()
    b["day"] = ny[sel].date
    g = b.groupby("day")
    out = pd.DataFrame({"t0": g.apply(lambda x: x.index[0]), "open": g.open.first(), "close": g.close.last(), "n": g.size()})
    out = out[out.n >= max(1, int(out.n.median() * 0.5))]  # onvolledige blokken (feestdagen) weg
    out["r"] = out.close / out.open - 1 - COST_FRAC
    return out


def same_resolution(df: pd.DataFrame) -> pd.DataFrame:
    """Houdt alleen jaren met de fijnste resolutie per maand (bijv. H4-export bevat vóór mid-2016 alleen dagcandles)."""
    gap = pd.Series(df.index[1:] - df.index[:-1], index=df.index[:-1]).dt.total_seconds()
    med = gap.median()
    ym = gap.index.year * 100 + gap.index.month
    per_month = gap.groupby(ym).median()
    ok = per_month[per_month <= med * 1.5].index
    return df[(df.index.year * 100 + df.index.month).isin(ok)]


def st(r) -> dict:
    r = np.asarray(r, float) * 100
    if len(r) < 2:
        return {"n": int(len(r))}
    sd = r.std(ddof=1)
    return {"n": int(len(r)), "gem_pct": round(float(r.mean()), 4), "t": round(float(r.mean() / (sd / math.sqrt(len(r)))), 2),
            "winrate": round(float((r > 0).mean() * 100), 1)}


def run(path: str) -> dict:
    df = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    df = same_resolution(df)
    b = blocks(df)
    n = len(b)
    parts = {"ontwikkeling": b.r.iloc[: int(n * .6)], "validatie": b.r.iloc[int(n * .6): int(n * .8)], "test": b.r.iloc[int(n * .8):]}
    res = {"periode": [str(b.t0.iloc[0].date()), str(b.t0.iloc[-1].date())], "alles": st(b.r), **{k: st(v) for k, v in parts.items()}}
    yrs = pd.Series(b.r.values, index=pd.DatetimeIndex(b.t0).year)
    res["per_jaar_gem_pct"] = {int(y): round(float(v.mean() * 100), 4) for y, v in yrs.groupby(level=0)}
    res["bevestigd"] = bool(all(res[k].get("gem_pct", -1) > 0 for k in parts) and res["alles"].get("t", 0) >= 2)
    return res


def main():
    res = run(sys.argv[1])
    name = sys.argv[2] if len(sys.argv) > 2 else Path(sys.argv[1]).stem
    Path("reports").mkdir(exist_ok=True)
    Path(f"reports/s1_any_{name}.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
