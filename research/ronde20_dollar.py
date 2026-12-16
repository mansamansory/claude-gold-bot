"""Ronde 20 — goud en de dollar (vooraf vastgelegd: research/prereg_ronde20_dollar.md, vóór de data er was).
Gebruik: python -m research.ronde20_dollar <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> <map met dukascopy_EURUSD_M1_*.csv>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde16 import verdict

COST_F = 0.32 / 3650
SWL, SWS = -0.766 / 3650, 0.251 / 3650


def load_utc(path, end="2024-12-01"):
    d = pd.read_csv(path, usecols=["open_utc", "open", "close"])
    d["open_utc"] = pd.to_datetime(d["open_utc"], utc=True).dt.tz_localize(None)
    d = d.drop_duplicates("open_utc", keep="last").sort_values("open_utc")
    return d[d.open_utc < pd.Timestamp(end)].set_index("open_utc")


def eur_files(folder):
    """Per jaar één bron: HistData (aanvulling 16-12-2026) als die er is, anders Dukascopy."""
    by_year = {}
    for f in sorted(Path(folder).glob("dukascopy_EURUSD_M1_*.csv")):
        by_year[f.stem[-4:]] = f
    for f in sorted(Path(folder).glob("histdata_EURUSD_M1_*.csv")):
        by_year[f.stem[-4:]] = f
    return [by_year[y] for y in sorted(by_year)]


def load_eur(folder):
    parts = [load_utc(f) for f in eur_files(folder)]
    return pd.concat(parts).sort_index() if parts else pd.DataFrame(columns=["open", "close"])


def five(df):
    x = df.open.resample("5min").first()
    return x[x.index.weekday < 5]


def h20a(gold, eur, costs=True):
    g, e = five(gold), five(eur)
    j = pd.concat([g, e], axis=1, keys=["g", "e"], sort=True).dropna()
    rg, re_ = np.log(j.g).diff(), np.log(j.e).diff()
    zg = rg / rg.rolling(2000, min_periods=500).std().shift(1)
    ze = re_ / re_.rolling(2000, min_periods=500).std().shift(1)
    G, idx = j.g.to_numpy(), j.index
    out, i = [], 0
    zgv, zev = zg.to_numpy(), ze.to_numpy()
    while i < len(j) - 3:
        if np.isfinite(zev[i]) and np.isfinite(zgv[i]) and abs(zev[i]) > 2.5 and abs(zgv[i]) < 0.5 \
                and idx[i + 3] - idx[i] == pd.Timedelta("15min"):
            side = 1 if zev[i] > 0 else -1
            r = side * (G[i + 3] / G[i] - 1) - (COST_F if costs else 0)
            out.append((idx[i], side, r * 100))
            i += 4
        else:
            i += 1
    return out


def daily(df):
    x = df.close.resample("1D").last()
    return x[x.index.weekday < 5].dropna()


def h20b(gold, eur, costs=True):
    j = pd.concat([daily(gold), daily(eur)], axis=1, keys=["g", "e"], sort=True).dropna()
    rg, re_ = j.g.pct_change(), j.e.pct_change()
    zg = rg / rg.rolling(60).std().shift(1)
    ze = re_ / re_.rolling(60).std().shift(1)
    out = []
    for k in range(61, len(j) - 1):
        side = -1 if (zg.iloc[k] > 1 and ze.iloc[k] < -1) else (1 if (zg.iloc[k] < -1 and ze.iloc[k] > 1) else 0)
        if not side:
            continue
        r = side * (j.g.iloc[k + 1] / j.g.iloc[k] - 1)
        if costs:
            r += -COST_F + (SWL if side == 1 else SWS)
        out.append((j.index[k], side, r * 100))
    return out


def split(rows):
    s = pd.Series([r for _, _, r in rows], index=pd.DatetimeIndex([t for t, _, _ in rows]))
    y = s.index.year
    return {"ontwikkeling": summ(s[y <= 2014]), "validatie": summ(s[(y >= 2015) & (y <= 2019)]),
            "test": summ(s[(y >= 2020) & (y <= 2024)])}, sorted(set(y))


def main(gold, silver, folder):
    eur = load_eur(folder)
    if eur.empty:
        print("Geen EURUSD-data gevonden — eerst de download (waakhondvlag EXPORT_DOLLAR).")
        return 1
    g, s = load_utc(gold), load_utc(silver)
    dev_years = len({y for y in eur.index.year if y <= 2014})
    if dev_years < 8:
        print(f"Te weinig ontwikkelingsjaren EURUSD ({dev_years} < 8): uitstel, geen oordeel (vooraf vastgelegd).")
        return 1
    req_t = teller.register("ronde20_dollar", 2, "2026-12-15")
    res = {"vereiste_t": round(req_t, 2), "eurusd_van_tot": [str(eur.index[0]), str(eur.index[-1])]}
    for name, fn in (("H20A_dollar_leidt_5min", h20a), ("H20B_dagdivergentie_herstelt", h20b)):
        sp, years = split(fn(g, eur))
        a, b = verdict(sp, req_t)
        zil = summ([r for t, _s, r in fn(s, eur, costs=False) if t.year <= 2024])
        res[name] = {**sp, "zilver_bruto": zil, "route_A": a, "route_B": b,
                     "geslaagd": bool((a or b) and zil.get("gem_pct", -1) > 0)}
    Path("research/data/ronde20_resultaat.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
