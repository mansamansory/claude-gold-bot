"""Ronde 35 — cobalt in yuan vs dollar (prereg: research/prereg_ronde35_cobalt_yuan.md).
USD/CNY via broker USDCNH (vanaf 11-2015; FRED was op de pc niet bereikbaar)."""
import json
import numpy as np
import pandas as pd
from research import teller
from research.ronde34_cobalt import evalr, rules, stats


def main():
    req = teller.register("ronde35_cobalt_yuan", 7, "2026-12-20")
    x = pd.read_csv("research/data/cobalt_imf_maand.csv")
    x.index = pd.PeriodIndex(x.maand, freq="M")
    fx = pd.read_csv("research/data/usdcnh_D1.csv")
    fx["m"] = pd.to_datetime(fx.time_utc, unit="s").dt.to_period("M")
    fxm = fx.groupby("m").close.mean()
    fxm = fxm[fxm.index >= pd.Period("2016-01", "M")]
    usd = x.cobalt[(x.index >= fxm.index[0]) & (x.index <= fxm.index[-1])]
    cny = (usd * fxm.reindex(usd.index)).dropna()
    usd = usd.reindex(cny.index)
    res = {"vereiste_t_teller": round(req, 2), "periode": f"{cny.index[0]}–{cny.index[-1]}", "regels": {}}
    win = lambda e: e[(e.index.year >= 2016) & (e.index.year <= 2024)]
    for (k, pu), (_, pc) in zip(rules(usd).items(), rules(cny).items()):
        res["regels"][k] = {"USD": stats(win(evalr(usd, pu))), "CNY": stats(win(evalr(cny, pc)))}
    ru, rc = np.log(usd).diff(), np.log(cny).diff()
    res["correlatie_maandrendement"] = round(float(ru.corr(rc)), 3)
    res["jaarvol_pct"] = {"USD": round(float(ru.std() * np.sqrt(12) * 100), 1),
                          "CNY": round(float(rc.std() * np.sqrt(12) * 100), 1),
                          "USDCNY": round(float(np.log(fxm).diff().std() * np.sqrt(12) * 100), 1)}
    res["stand"] = {str(i): {"USD": round(float(usd[i])), "CNY": round(float(cny[i]))} for i in cny.index[-8:]}
    # SMM-weekcijfers 2026 (nieuws, incl. 13% btw) ter controle China ↔ LME
    smm = {"2026-04": 413000, "2026-05": 425000, "2026-07": 383500}
    res["china_spot_vs_lme"] = {m: {"SMM_yuan_incl_btw": v, "SMM_ex_btw": round(v / 1.13),
                                    "LME_x_koers": round(float(cny.get(pd.Period(m, "M"), np.nan)))}
                                for m, v in smm.items()}
    open("research/data/ronde35_uitslag.json", "w").write(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
