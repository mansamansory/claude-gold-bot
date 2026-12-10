"""Ronde Y (meerdere markten, trendvolgen) — VOORAF vastgelegd 10-12-2026, vóór de eerste run.
Opdracht eigenaar: 'voer de testen uit en haal naar boven welke koersen/markten het meest winstgevend zijn'.

Data (dagslot): Federal Reserve H.10 via github.com/datasets/exchange-rates (EUR, GBP, AUD, NZD, JPY, CAD, CHF tegen
USD; 1971/1999 → 12-2026), WTI en Brent (github.com/datasets/oil-prices, EIA), aardgas Henry Hub (datasets/natural-gas),
goud en zilver (Pepperstone D1 2007 → 11-2026), platina (Pepperstone H4 → dagslot, 2012 → 11-2026).
Bron methode: Moskowitz, Ooi & Pedersen (2012); Hurst, Ooi & Pedersen (2017) 'A Century of Evidence on
Trend-Following Investing' (67 markten, 1880-2016).

Regels (per markt identiek; positie +1 long / −1 short; besloten op het slot, ingaand de volgende dag):
 Y1 TSMOM: teken van het rendement over 252 dagen; elke 21 handelsdagen herzien.
 Y2 MA-kruising: teken van SMA50 − SMA200, dagelijks.
 Y3 Donchian (turtle): long bij slot boven het hoogste slot van 55 dagen, uit bij slot onder het laagste van 20 dagen;
    short gespiegeld; anders vlak.
Positiegrootte: volatiliteitsdoel 10% per jaar (60-dagen-volatiliteit van gisteren), maximaal 3× hefboom.
Kosten per wissel (deel van de positie): FX 0,01%, goud 0,01%, olie 0,05%, zilver 0,07%, aardgas 0,15%, platina 0,15%.
Financiering (CFD) op de open positie: 3% per jaar (FX 1,5%), long én short (voorzichtig).
Perioden: ontwikkeling t/m 2014, validatie 2015-19, test 2020-24, info 2025-26.
Hypothesen voor de teller (3): de PORTEFEUILLE (gelijk gewicht over alle markten met data) per regel Y1/Y2/Y3.
Geslaagd als: ontwikkeling Sharpe > 0 en t ≥ vereiste t, validatie Sharpe > 0, test Sharpe > 0.
De ranglijst PER MARKT is beschrijvend (veel markten × regels = veel kansen op toeval) en geen bewijs op zich;
een markt telt als 'sterk' alleen als validatie én test beide Sharpe ≥ 0,3 hebben en ontwikkeling > 0.
Gebruik: python -m research.multi_market_y <ext-map> <pepperstone-datamap>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller

COST = {"FX": 0.0001, "XAU": 0.0001, "WTI": 0.0005, "BRENT": 0.0005, "XAG": 0.0007, "GAS": 0.0015, "XPT": 0.0015}
FIN = {"FX": 0.015}
PERIODS = {"ontwikkeling": (1900, 2014), "validatie": (2015, 2019), "test": (2020, 2024), "info_2025_26": (2025, 2026)}


def load_all(ext: Path, pep: Path) -> dict[str, pd.Series]:
    out = {}
    fx = pd.read_csv(ext / "exchange-rates/data/daily.csv", parse_dates=["Date"])
    for country, name in (("Euro", "EURUSD"), ("United Kingdom", "GBPUSD"), ("Australia", "AUDUSD"),
                          ("New Zealand", "NZDUSD"), ("Japan", "USDJPY"), ("Canada", "USDCAD"), ("Switzerland", "USDCHF")):
        s = fx[fx.Country == country].set_index("Date")["Exchange rate"]
        out[name] = pd.to_numeric(s, errors="coerce").replace(0, np.nan).dropna()
    for f, name in (("oil-prices/data/wti-daily.csv", "WTI"), ("oil-prices/data/brent-daily.csv", "BRENT"),
                    ("natural-gas/data/daily.csv", "GAS")):
        d = pd.read_csv(ext / f, parse_dates=["Date"]).set_index("Date")["Price"]
        out[name] = pd.to_numeric(d, errors="coerce").where(lambda x: x > 0).dropna()
    for sym, name in (("XAUUSD", "XAU"), ("XAGUSD", "XAG")):
        d = pd.read_csv(pep / f"history_{sym}_D1.csv", parse_dates=["open_utc"])
        out[name] = d.set_index(d.open_utc.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
                                + pd.Timedelta(days=1))["close"]
    h = pd.read_csv(pep / "history_XPTUSD_H4.csv", parse_dates=["open_utc"])
    srv = h.open_utc.dt.tz_convert("America/New_York").dt.tz_localize(None) + pd.Timedelta(hours=7)
    out["XPT"] = h.set_index(srv)["close"].resample("1D").last().dropna()
    for k in out:
        out[k] = out[k][~out[k].index.duplicated(keep="last")].sort_index()
    return out


def kind(name):
    return "FX" if name.endswith(("USD", "JPY", "CAD", "CHF")) and name not in ("XAU", "XAG", "XPT") else name


def positions(p: pd.Series, rule: str) -> pd.Series:
    if rule == "Y1":
        sig = np.sign(p / p.shift(252) - 1)
        pos = sig.copy() * np.nan
        pos.iloc[::21] = sig.iloc[::21]
        return pos.ffill().fillna(0)
    if rule == "Y2":
        return np.sign(p.rolling(50).mean() - p.rolling(200).mean()).fillna(0)
    hi55, lo55 = p.rolling(55).max().shift(1), p.rolling(55).min().shift(1)
    hi20, lo20 = p.rolling(20).max().shift(1), p.rolling(20).min().shift(1)
    pos, cur = np.zeros(len(p)), 0
    P, H55, L55, H20, L20 = p.to_numpy(), hi55.to_numpy(), lo55.to_numpy(), hi20.to_numpy(), lo20.to_numpy()
    for i in range(len(p)):
        if np.isnan(H55[i]):
            continue
        if cur == 1 and P[i] < L20[i]:
            cur = 0
        elif cur == -1 and P[i] > H20[i]:
            cur = 0
        if cur == 0:
            cur = 1 if P[i] > H55[i] else (-1 if P[i] < L55[i] else 0)
        pos[i] = cur
    return pd.Series(pos, index=p.index)


def daily_returns(p: pd.Series, rule: str, name: str) -> pd.Series:
    r = p.pct_change()
    vol = r.rolling(60).std() * math.sqrt(252)
    lev = (0.10 / vol).clip(upper=3).shift(1)
    w = (positions(p, rule) * lev).shift(1).fillna(0)          # besluit op slot t, geldt vanaf t+1
    k = kind(name)
    cost = COST[k] * w.diff().abs().fillna(0)
    fin = FIN.get(k, 0.03) / 252 * w.abs()
    return (w * r - cost - fin).dropna()


def stats(r: pd.Series) -> dict:
    if len(r) < 120 or r.std() == 0:
        return {"dagen": int(len(r))}
    sh = r.mean() / r.std() * math.sqrt(252)
    yrs = len(r) / 252
    eq = (1 + r).cumprod()
    dd = float((eq / eq.cummax() - 1).min())
    return {"jaren": round(yrs, 1), "rendement_pj_pct": round(float(r.mean() * 252 * 100), 2), "sharpe": round(float(sh), 2),
            "t": round(float(sh * math.sqrt(yrs)), 2), "max_dd_pct": round(dd * 100, 1)}


def per_period(r: pd.Series) -> dict:
    return {k: stats(r[(r.index.year >= a) & (r.index.year <= b)]) for k, (a, b) in PERIODS.items()}


def main(ext, pep):
    req = teller.register("ronde Y (trendvolgen multi-markt, 3 portefeuilles) 10-12", 3, "2026-12-10")
    data = load_all(Path(ext), Path(pep))
    res = {"vereiste_t": round(req, 2), "markten": {k: [str(v.index[0].date()), str(v.index[-1].date())] for k, v in data.items()},
           "per_markt": {}, "portefeuille": {}}
    for rule in ("Y1", "Y2", "Y3"):
        rets = {}
        for name, p in data.items():
            rr = daily_returns(p, rule, name)
            rets[name] = rr
            pp = per_period(rr)
            o, v, t = pp["ontwikkeling"], pp["validatie"], pp["test"]
            pp["sterk"] = bool(o.get("sharpe", -1) > 0 and v.get("sharpe", -1) >= 0.3 and t.get("sharpe", -1) >= 0.3)
            res["per_markt"].setdefault(name, {})[rule] = pp
        df = pd.DataFrame(rets)
        port = df.mean(axis=1, skipna=True).dropna()
        port = port[port.index >= "1990-01-01"]
        pp = per_period(port)
        o, v, t = pp["ontwikkeling"], pp["validatie"], pp["test"]
        pp["geslaagd"] = bool(o.get("sharpe", -1) > 0 and o.get("t", 0) >= req and v.get("sharpe", -1) > 0 and t.get("sharpe", -1) > 0)
        res["portefeuille"][rule] = pp
        print(rule, "portefeuille", json.dumps(pp), flush=True)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/multi_market_y.json").write_text(json.dumps(res, indent=1))
    rows = []
    for name, d in res["per_markt"].items():
        for rule, pp in d.items():
            v, t = pp["validatie"].get("sharpe"), pp["test"].get("sharpe")
            if v is not None and t is not None:
                rows.append((round((v + t) / 2, 2), name, rule, pp["ontwikkeling"].get("sharpe"), v, t,
                             pp["test"].get("rendement_pj_pct"), pp["info_2025_26"].get("sharpe"), pp["sterk"]))
    rows.sort(reverse=True)
    print("ranglijst (gem Sharpe val+test) | markt | regel | ontw | val | test | test %/jr | 2025-26 | sterk")
    for r in rows:
        print(r)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
