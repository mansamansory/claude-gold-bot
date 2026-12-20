"""Ronde 34 — cobalt maandanalyse (prereg: research/prereg_ronde34_cobalt.md)."""
import json
import numpy as np
import pandas as pd
from research import teller

COST = 0.005


def rules(p):
    lr = np.log(p)
    out = {"S1_trend12": np.sign(lr - lr.shift(12)), "S2_trend6": np.sign(lr - lr.shift(6)),
           "S3_trend3": np.sign(lr - lr.shift(3))}
    ma = p.rolling(10).mean()
    out["S4_ma10"] = np.sign(p - ma)
    out["S5_ma10_long"] = (p > ma).astype(float).where(ma.notna())
    out["S6_terugkeer3"] = -np.sign(lr - lr.shift(3))
    out["B_kopen_houden"] = pd.Series(1.0, index=p.index)
    return out


def evalr(p, pos):
    r = np.log(p).diff()
    fwd = r.shift(-2)                       # signaal t → rendement t+1→t+2
    pos = pos.fillna(0)
    cost = pos.diff().abs().fillna(0) * COST
    return (pos * fwd - cost).dropna()


def stats(s):
    s = s.dropna()
    if len(s) < 12:
        return {"n": len(s)}
    t = s.mean() / s.std(ddof=1) * np.sqrt(len(s))
    g, l = s[s > 0].sum(), -s[s < 0].sum()
    return {"n": len(s), "gem_pct_mnd": round(s.mean() * 100, 3), "jaar_pct": round(s.mean() * 1200, 1),
            "t": round(float(t), 2), "PF": round(float(g / l), 2) if l else None,
            "max_daling_pct": round(float((s.cumsum() - s.cumsum().cummax()).min() * 100), 1)}


def main():
    req = teller.register("ronde34_cobalt", 7, "2026-12-20")
    x = pd.read_csv("research/data/cobalt_imf_maand.csv")
    x.index = pd.PeriodIndex(x.maand, freq="M")
    res = {"vereiste_t_teller": round(req, 2), "regels": {}}
    p = x.cobalt
    for k, pos in rules(p).items():
        e = evalr(p, pos)
        y = e.index.year
        res["regels"][k] = {"1990_2007": stats(e[(y >= 1990) & (y <= 2007)]),
                            "2008_2024": stats(e[(y >= 2008) & (y <= 2024)]),
                            "1990_2024": stats(e[(y >= 1990) & (y <= 2024)])}
        a, b, c = (res["regels"][k][q] for q in ("1990_2007", "2008_2024", "1990_2024"))
        res["regels"][k]["werkt"] = bool(a.get("gem_pct_mnd", -1) > 0 and b.get("gem_pct_mnd", -1) > 0
                                         and c.get("t", 0) >= 1.65)
    for m in ("koper", "nikkel"):
        e = evalr(x[m], rules(x[m])["S1_trend12"])
        y = e.index.year
        res[f"S1_{m}_1990_2024"] = stats(e[(y >= 1990) & (y <= 2024)])
    r = np.log(p).diff()
    rr = r[(r.index.year >= 1990) & (r.index.year <= 2024)]
    res["autocorr"] = {f"lag{k}": round(float(rr.autocorr(k)), 3) for k in (1, 2, 3, 12)}
    res["jaarvol_pct"] = round(float(rr.std() * np.sqrt(12) * 100), 1)
    for m in ("koper", "nikkel"):
        q = np.log(x[m]).diff()
        q = q[(q.index.year >= 1990) & (q.index.year <= 2024)]
        res[f"jaarvol_{m}_pct"] = round(float(q.std() * np.sqrt(12) * 100), 1)
        res[f"autocorr_{m}"] = {f"lag{k}": round(float(q.autocorr(k)), 3) for k in (1, 2)}
    res["stand_imf"] = {str(i): round(float(v)) for i, v in p.tail(14).items()}
    open("research/data/ronde34_uitslag.json", "w").write(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
