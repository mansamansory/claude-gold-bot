"""AI-filter voor S1 (meta-labeling + marktregime) — VOORAF vastgelegd (01-12-2026, akkoord eigenaar 14:13).

Vraag: kan een model, met alleen informatie die vóór de S1-instap bekend is, de S1-dagen herkennen waarop het
Aziatische blok (17:00-21:00 NY = servertijd 00:00-04:00) beter/slechter loopt? De AI voorspelt NIET de koers
zelf; hij beslist alleen of de bestaande S1-kandidaat die dag wel of niet meedoet.

Data: H4 (echte H4 jun-2016 t/m nov-2026) + D1 voor XAUUSD; zelfde voor XAGUSD (kruistoets).
Label per dag: rendement S1-blok (slot/open − 1) na kosten (goud 0,32/3650; zilver 0,031 USD/oz relatief); y = 1 als > 0.
Kenmerken (allemaal bekend vóór 17:00 NY, dus vóór het blok; GEEN toekomstinformatie):
  r1d, r5d, r20d       rendement vorige 1 / 5 / 20 handelsdagen (D1-slot t/m gisteren)
  atr_pct              ATR(14) D1 / slot (volatiliteit)
  vol_ratio            ATR(5)/ATR(20) D1 (wordt de markt onrustiger?)
  trend50, trend200    slot / SMA50 − 1, slot / SMA200 − 1 (regime)
  pos20                plaats van het slot binnen de range van 20 dagen (0 = bodem, 1 = top)
  prev_h4              rendement van het laatste H4-blok vóór S1 (13:00-17:00 NY)
  prev_s1              rendement van het S1-blok van gisteren
  weekday              dag van de week (servertijd)
Model: HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05, l2=1.0), vast.
Walk-forward: train op alle jaren vóór jaar J (minimaal 2016-06 t/m 2018), voorspel jaar J (2019 … 2026).
Regel: S1 meedoen als P(winst) ≥ de mediaan van de trainingsvoorspellingen (≈ de helft van de dagen).
Criteria (vooraf):
  1. Buiten-steekproef (2019-2026): gem. rendement 'meedoen'-dagen > gem. 'overslaan'-dagen, verschil t ≥ 2,0.
  2. Verbetering in minstens 6 van de 8 jaren.
  3. Kruistoets: het op goud getrainde model, toegepast op zilver, geeft ook 'meedoen' > 'overslaan'.
Haalt het filter dit niet, dan wordt het NIET gebruikt (S1 blijft ongefilterd gemeten).
Ook gerapporteerd (beschrijvend, geen criterium): S1-gemiddelde per regime (trend op/neer × volatiliteit hoog/laag).
Gebruik: python -m research.s1_ai_filter <datamap>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

NY = "America/New_York"
FEATS = ["r1d", "r5d", "r20d", "atr_pct", "vol_ratio", "trend50", "trend200", "pos20", "prev_h4", "prev_s1", "weekday"]


def load(p) -> pd.DataFrame:
    d = pd.read_csv(p, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    return d[~d.index.duplicated(keep="last")][["open", "high", "low", "close"]]


def build(h4_path, d1_path, cost_fn) -> pd.DataFrame:
    h4 = load(h4_path)
    h4 = h4[h4.index >= "2016-06-01"]
    ny = h4.index.tz_convert(NY)
    h4 = h4.assign(nyh=ny.hour, srv=(ny + pd.Timedelta(hours=7)).date)
    s1 = h4[h4.nyh == 17].copy()
    s1["ret"] = s1.close / s1.open - 1 - cost_fn(s1.open)
    s1 = s1.groupby("srv").last()                      # één blok per serverdag
    pre = h4[h4.nyh == 13].groupby("srv").last()       # blok 13:00-17:00 NY = vóór S1 (vorige serverdag)
    d1 = load(d1_path)
    dny = d1.index.tz_convert(NY)
    d1 = d1.assign(srv=(dny + pd.Timedelta(hours=7)).date)
    d1 = d1[pd.to_datetime(d1.srv).dt.weekday < 5].groupby("srv").last()
    pc = d1.close.shift(1)
    tr = pd.concat([d1.high - d1.low, (d1.high - pc).abs(), (d1.low - pc).abs()], axis=1).max(axis=1)
    f = pd.DataFrame(index=d1.index)
    f["r1d"] = d1.close.pct_change(1)
    f["r5d"] = d1.close.pct_change(5)
    f["r20d"] = d1.close.pct_change(20)
    f["atr_pct"] = tr.rolling(14).mean() / d1.close
    f["vol_ratio"] = tr.rolling(5).mean() / tr.rolling(20).mean()
    f["trend50"] = d1.close / d1.close.rolling(50).mean() - 1
    f["trend200"] = d1.close / d1.close.rolling(200).mean() - 1
    lo, hi = d1.low.rolling(20).min(), d1.high.rolling(20).max()
    f["pos20"] = (d1.close - lo) / (hi - lo)
    # kenmerken van serverdag D (t/m slot) gelden voor het S1-blok van de VOLGENDE serverdag
    days = list(s1.index)
    rows = []
    d1_days = list(f.index)
    pos = {d: i for i, d in enumerate(d1_days)}
    s1_ret = s1.ret
    for k, day in enumerate(days):
        prev_days = [d for d in d1_days if d < day]
        if not prev_days:
            continue
        pdy = prev_days[-1]
        row = f.loc[pdy].to_dict()
        row["prev_h4"] = (pre.loc[pdy].close / pre.loc[pdy].open - 1) if pdy in pre.index else np.nan
        row["prev_s1"] = s1_ret.iloc[k - 1] if k > 0 else np.nan
        row["weekday"] = pd.Timestamp(day).weekday()
        row["ret"] = s1_ret.loc[day]
        row["day"] = pd.Timestamp(day)
        rows.append(row)
    out = pd.DataFrame(rows).dropna()
    return out.set_index("day")


def model():
    return HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05, l2_regularization=1.0,
                                          random_state=0)


def tstat(a) -> float:
    a = np.asarray(a, float)
    return float(a.mean() / (a.std(ddof=1) / math.sqrt(len(a)))) if len(a) > 1 and a.std(ddof=1) else 0.0


def diff_t(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return float((a.mean() - b.mean()) / se) if se else 0.0


def walk_forward(g: pd.DataFrame):
    preds = []
    models = {}
    for year in range(2019, 2027):
        tr = g[g.index.year < year]
        te = g[g.index.year == year]
        if te.empty:
            continue
        m = model().fit(tr[FEATS], (tr.ret > 0).astype(int))
        thr = float(np.median(m.predict_proba(tr[FEATS])[:, 1]))
        p = m.predict_proba(te[FEATS])[:, 1]
        preds.append(te.assign(p=p, meedoen=p >= thr))
        models[year] = (m, thr)
    return pd.concat(preds), models


def summarize(o: pd.DataFrame) -> dict:
    t, s = o[o.meedoen].ret * 100, o[~o.meedoen].ret * 100
    per_year = {}
    for y, g in o.groupby(o.index.year):
        a, b = g[g.meedoen].ret, g[~g.meedoen].ret
        per_year[int(y)] = {"meedoen_gem_pct": round(float(a.mean() * 100), 4), "overslaan_gem_pct": round(float(b.mean() * 100), 4),
                            "beter": bool(a.mean() > b.mean())}
    return {"alle_dagen": {"n": int(len(o)), "gem_pct": round(float(o.ret.mean() * 100), 4), "t": round(tstat(o.ret), 2)},
            "meedoen": {"n": int(len(t)), "gem_pct": round(float(t.mean()), 4), "t": round(tstat(t), 2)},
            "overslaan": {"n": int(len(s)), "gem_pct": round(float(s.mean()), 4), "t": round(tstat(s), 2)},
            "verschil_t": round(diff_t(t, s), 2), "jaren_beter": sum(v["beter"] for v in per_year.values()),
            "per_jaar": per_year}


def regimes(g: pd.DataFrame) -> dict:
    up = g.trend200 > 0
    hv = g.atr_pct > g.atr_pct.median()
    out = {}
    for name, m in (("trend_op_vol_hoog", up & hv), ("trend_op_vol_laag", up & ~hv),
                     ("trend_neer_vol_hoog", ~up & hv), ("trend_neer_vol_laag", ~up & ~hv)):
        r = g[m].ret * 100
        out[name] = {"n": int(len(r)), "gem_pct": round(float(r.mean()), 4), "t": round(tstat(r), 2)}
    return out


def main():
    d = Path(sys.argv[1])
    gold = build(d / "history_XAUUSD_H4.csv", d / "history_XAUUSD_D1.csv", lambda px: 0.32 / 3650.0)
    silver = build(d / "history_XAGUSD_H4.csv", d / "history_XAGUSD_D1.csv", lambda px: 0.031 / px)
    oos, models = walk_forward(gold)
    res = {"goud_buiten_steekproef": summarize(oos), "regimes_goud": regimes(gold), "regimes_zilver": regimes(silver)}
    # kruistoets: model getraind op goud t/m jaar J−1 toegepast op zilver jaar J
    sv = []
    for year, (m, thr) in models.items():
        te = silver[silver.index.year == year]
        if len(te):
            sv.append(te.assign(meedoen=m.predict_proba(te[FEATS])[:, 1] >= thr))
    res["zilver_kruistoets"] = summarize(pd.concat(sv))
    g = res["goud_buiten_steekproef"]
    res["geslaagd"] = bool(g["meedoen"]["gem_pct"] > g["overslaan"]["gem_pct"] and g["verschil_t"] >= 2.0
                           and g["jaren_beter"] >= 6
                           and res["zilver_kruistoets"]["meedoen"]["gem_pct"] > res["zilver_kruistoets"]["overslaan"]["gem_pct"])
    Path("reports").mkdir(exist_ok=True)
    Path("reports/s1_ai_filter.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items()}, indent=1))


if __name__ == "__main__":
    main()
