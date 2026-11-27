"""FASE 6 — compact machinelearningmodel op echte XAUUSD-data (+ zilver en S&P 500 als context).

Doel (label, 'triple barrier'): vanaf de close van een M15-candle, raakt de prijs binnen H candles
eerst +TP×ATR (winst) of eerst −SL×ATR (verlies)? Apart voor LONG en SHORT.
Features: uitsluitend uit afgeronde candles t/m het beslismoment (geen look-ahead).
Split: chronologisch 60/20/20 (ontwikkeling/validatie/test), identiek aan eerdere studies.
Model: HistGradientBoostingClassifier (compact, lokaal). Drempel gekozen op VALIDATIE, test 1×.
Evaluatie: sequentiële simulatie (max 1 positie), resultaat in R na kosten, vs. basislijn.
Gebruik: python -m research.ml_study <xau.csv> <xag.csv> <us500.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

TP, SL, H = 1.5, 1.0, 16          # 1,5R doel, 1R stop, max 4 uur
COST_USD = 0.32                   # spread 20 + slippage 5 punten + commissie (USD per ounce)


def load(path: str, tf: str = "15min") -> pd.DataFrame:
    d = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    return d.resample(tf, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum"}).dropna()


def atr(d: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = d.close.shift(1)
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def rsi(c: pd.Series, n: int = 14) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def features(g: pd.DataFrame, s: pd.DataFrame, x: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=g.index)
    a = atr(g)
    f["atr_pct"] = a / g.close
    f["atr_rank"] = f.atr_pct.rolling(960, min_periods=200).rank(pct=True)  # ±10 dagen
    for k in (1, 4, 16, 64):
        f[f"ret{k}"] = g.close.pct_change(k) / f.atr_pct
    for n in (20, 50, 200):
        f[f"ema{n}"] = (g.close - g.close.ewm(span=n, adjust=False).mean()) / a
    f["rsi"] = rsi(g.close)
    rng = (g.high - g.low).replace(0, np.nan)
    f["body"] = (g.close - g.open) / rng
    f["upper"] = (g.high - g[["open", "close"]].max(axis=1)) / rng
    f["lower"] = (g[["open", "close"]].min(axis=1) - g.low) / rng
    f["pos_day"] = (g.close - g.low.rolling(96).min()) / (g.high.rolling(96).max() - g.low.rolling(96).min())
    ny = g.index.tz_convert("America/New_York")
    f["hour_ny"] = ny.hour + ny.minute / 60
    f["weekday"] = ny.weekday
    for name, o in (("xag", s), ("spx", x)):
        oc = o.close.reindex(g.index).ffill(limit=4)
        for k in (1, 4, 16):
            f[f"{name}_ret{k}"] = oc.pct_change(k, fill_method=None)
    f["gold_silver_chg16"] = (g.close / s.close.reindex(g.index).ffill(limit=4)).pct_change(16, fill_method=None)
    return f


def labels(g: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per candle i: uitkomst in R (na kosten) voor LONG en SHORT, en exit-index."""
    a = atr(g).to_numpy()
    c, hi, lo = g.close.to_numpy(), g.high.to_numpy(), g.low.to_numpy()
    n = len(g)
    rl, rs, ex = np.full(n, np.nan), np.full(n, np.nan), np.full(n, -1)
    for i in range(n - H - 1):
        d = a[i]
        if not d or np.isnan(d):
            continue
        cost_r = COST_USD / (SL * d)
        for side in (1, -1):
            tp, sl = c[i] + side * TP * d, c[i] - side * SL * d
            r, j_exit = None, i + H
            for j in range(i + 1, i + H + 1):
                hit_sl = lo[j] <= sl if side > 0 else hi[j] >= sl
                hit_tp = hi[j] >= tp if side > 0 else lo[j] <= tp
                if hit_sl:              # bij twijfel (beide in één candle) telt de stop: conservatief
                    r, j_exit = -1.0, j
                    break
                if hit_tp:
                    r, j_exit = TP / SL, j
                    break
            if r is None:
                r = side * (c[i + H] - c[i]) / (SL * d)
            (rl if side > 0 else rs)[i] = r - cost_r
            ex[i] = max(ex[i], j_exit)
    return rl, rs, ex


def simulate(prob_l, prob_s, rl, rs, ex, thr) -> list[float]:
    """Sequentieel: max 1 positie; neem de richting met de hoogste kans als die ≥ drempel."""
    out, i, n = [], 0, len(rl)
    while i < n:
        pl, ps = prob_l[i], prob_s[i]
        side = 1 if pl >= ps else -1
        p = max(pl, ps)
        r = rl[i] if side > 0 else rs[i]
        if p >= thr and not np.isnan(r):
            out.append(float(r))
            i = max(ex[i], i + 1)
        else:
            i += 1
    return out


def summary(rs: list[float]) -> dict:
    if not rs:
        return {"trades": 0}
    a = np.array(rs)
    gw, gl = a[a > 0].sum(), -a[a <= 0].sum()
    eq = np.cumsum(a)
    dd = float((np.maximum.accumulate(eq) - eq).max())
    t = a.mean() / (a.std(ddof=1) / np.sqrt(len(a))) if len(a) > 1 else 0
    return {"trades": len(a), "winrate": round(float((a > 0).mean() * 100), 1), "gem_R": round(float(a.mean()), 3),
            "totaal_R": round(float(a.sum()), 1), "PF": round(float(gw / gl), 2) if gl else None,
            "maxDD_R": round(dd, 1), "t": round(float(t), 2)}


def main():
    g, s, x = (load(p) for p in sys.argv[1:4])
    F = features(g, s, x)
    rl, rs, ex = labels(g)
    df = F.assign(rl=rl, rs=rs, ex=ex).dropna()
    n = len(df)
    parts = {"ontwikkeling": df.iloc[:int(n * .6)], "validatie": df.iloc[int(n * .6):int(n * .8)],
             "test": df.iloc[int(n * .8):]}
    cols = list(F.columns)
    tr = parts["ontwikkeling"]
    # 'embargo': laatste H candles van training niet gebruiken (labels kijken H candles vooruit)
    tr = tr.iloc[:-H]
    models = {}
    for side, col in (("L", "rl"), ("S", "rs")):
        m = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05,
                                           min_samples_leaf=200, l2_regularization=1.0, random_state=7)
        m.fit(tr[cols], (tr[col] > 0).astype(int))
        models[side] = m
    report = {}
    idx = {k: v.index for k, v in parts.items()}
    pos = {k: np.searchsorted(df.index, v[0]) for k, v in idx.items()}
    for name, p in parts.items():
        pl = models["L"].predict_proba(p[cols])[:, 1]
        ps = models["S"].predict_proba(p[cols])[:, 1]
        exr = p.ex.to_numpy() - pos[name]  # exit-index relatief binnen het deel
        report[name] = {"basis_altijd_long": summary(list(p.rl.to_numpy()[::H])),
                        "basis_altijd_short": summary(list(p.rs.to_numpy()[::H]))}
        for thr in (0.40, 0.45, 0.50, 0.55):
            report[name][f"model_drempel_{thr}"] = summary(simulate(pl, ps, p.rl.to_numpy(), p.rs.to_numpy(),
                                                                     exr.astype(int), thr))
        report[name]["periode"] = [str(p.index[0]), str(p.index[-1])]
    imp = {}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/ml_study.json").write_text(json.dumps(report, indent=1, default=str))
    for name in parts:
        print(f"\n== {name} {report[name]['periode']}")
        for k, v in report[name].items():
            if k != "periode":
                print(f"  {k:24s} {v}")


if __name__ == "__main__":
    main()


def walk_forward(path_g, path_s, path_x, thr=0.50, first_month="2025-06"):
    """Elke maand opnieuw trainen op ALLE data tot die maand (min. embargo H), voorspel alleen die maand."""
    g, s, x = (load(p) for p in (path_g, path_s, path_x))
    F = features(g, s, x)
    rl, rs, ex = labels(g)
    df = F.assign(rl=rl, rs=rs, ex=ex).dropna()
    cols = list(F.columns)
    months = sorted({str(t)[:7] for t in df.index if str(t)[:7] >= first_month})
    res, per_month = [], {}
    for mth in months:
        test = df[df.index.strftime("%Y-%m") == mth]
        train = df[df.index < test.index[0]].iloc[:-H]
        ps_ = {}
        for side, col in (("L", "rl"), ("S", "rs")):
            m = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05,
                                               min_samples_leaf=200, l2_regularization=1.0, random_state=7)
            m.fit(train[cols], (train[col] > 0).astype(int))
            ps_[side] = m.predict_proba(test[cols])[:, 1]
        start = np.searchsorted(df.index, test.index[0])
        r = simulate(ps_["L"], ps_["S"], test.rl.to_numpy(), test.rs.to_numpy(),
                     (test.ex.to_numpy() - start).astype(int), thr)
        per_month[mth] = round(sum(r), 1)
        res += r
    return summary(res), per_month


if __name__ == "__main__" and len(sys.argv) > 4 and sys.argv[4] == "walk":
    pass
