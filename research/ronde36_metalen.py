"""Ronde 36 — welk metaal is goed genoeg voor 'kantoor 2' (prereg: research/prereg_ronde36_metalen_kantoor.md)."""
import json
import numpy as np
import pandas as pd
from research import teller
from research.ronde34_cobalt import evalr, rules, stats

# brokervoorwaarden 20-12-2026: spread (relatief) en swap per nacht (relatief, + = ontvangen)
VW = {"Copper": (22 * 1e-4 / 5.4787, -10.15e-4 / 5.4787, 2.06e-4 / 5.4787),
      "Nickel": (9.44 / 15096.78, -3.37377 / 15096.78, 2.9067 / 15096.78),
      "XAGUSD": (0.020 / 43.731, -0.01147 / 43.731, 0.00293 / 43.731)}


def daily(c, rule):
    if rule == "D1_donchian":
        hi55, lo55 = c.rolling(55).max().shift(1), c.rolling(55).min().shift(1)
        hi20, lo20 = c.rolling(20).max().shift(1), c.rolling(20).min().shift(1)
        pos, p = [], 0
        for i in range(len(c)):
            x = c.iloc[i]
            if p == 0:
                p = 1 if x > hi55.iloc[i] else -1 if x < lo55.iloc[i] else 0
            elif p == 1 and x < lo20.iloc[i]:
                p = 0
            elif p == -1 and x > hi20.iloc[i]:
                p = 0
            pos.append(p)
        return pd.Series(pos, index=c.index, dtype=float)
    if rule == "D2_sma50_200":
        return np.sign(c.rolling(50).mean() - c.rolling(200).mean())
    n = 252 if rule == "D3_trend12m" else 63
    s = np.sign(np.log(c) - np.log(c.shift(n)))
    wk = c.index.to_series().dt.isocalendar().week
    return s.where(wk != wk.shift(1)).ffill()                     # wekelijks bijstellen


def run_daily(b, m, rule):
    sp, sl, ss = VW[m]
    c = b.close
    pos = daily(c, rule).fillna(0).shift(1).fillna(0)          # signaal slot t → positie vanaf slot t+1
    r = c.pct_change().fillna(0)
    swap = np.where(pos > 0, sl, np.where(pos < 0, ss, 0)) * 1.4 * np.abs(pos)
    net = pos * r + swap - pos.diff().abs().fillna(0) * sp
    return net


def st(s):
    s = s[s != 0]
    if len(s) < 50:
        return {"n_dagen": len(s)}
    g, l = s[s > 0].sum(), -s[s < 0].sum()
    eq = (1 + s).cumprod()
    return {"n_dagen": len(s), "jaar_pct": round(float(s.mean() * 252 * 100), 1),
            "t": round(float(s.mean() / s.std() * np.sqrt(len(s))), 2), "PF": round(float(g / l), 2),
            "max_daling_pct": round(float((eq / eq.cummax() - 1).min() * 100), 1)}


def main():
    req = teller.register("ronde36_metalen_kantoor", 12, "2026-12-20")
    res = {"vereiste_t_teller": round(req, 2), "A_maand_1990_2024": {}, "B_broker_dag": {}}
    x = pd.read_csv("research/data/metalen_imf_maand.csv")
    x.index = pd.PeriodIndex(x.maand, freq="M")
    for m in ("koper", "nikkel", "zilver", "cobalt"):
        res["A_maand_1990_2024"][m] = {}
        for k, pos in rules(x[m].dropna()).items():
            e = evalr(x[m].dropna(), pos)
            res["A_maand_1990_2024"][m][k] = stats(e[(e.index.year >= 1990) & (e.index.year <= 2024)])
    for m in ("Copper", "Nickel", "XAGUSD"):
        b = pd.read_csv(f"research/data/broker_{m}_D1.csv")
        b.index = pd.to_datetime(b.time_utc, unit="s")
        b = b[b.index >= "2001-01-01"]
        res["B_broker_dag"][m] = {"van": str(b.index[0].date()), "tot": str(b.index[-1].date())}
        for rule in ("D1_donchian", "D2_sma50_200", "D3_trend12m", "D4_trend3m"):
            net = run_daily(b, m, rule)
            a, z, t = st(net[net.index.year <= 2020]), st(net[net.index.year >= 2021]), st(net)
            ok = bool((a.get("PF") or 0) >= 1.30 and (z.get("PF") or 0) >= 1.30 and (t.get("t") or 0) >= 1.65)
            res["B_broker_dag"][m][rule] = {"t/m_2020": a, "vanaf_2021": z, "alles": t, "goed_genoeg": ok}
            # zelfde regel zonder swap: hoeveel kost de financiering
            sp, sl, ss = VW[m]
            VW[m] = (sp, 0.0, 0.0)
            res["B_broker_dag"][m][rule]["alles_zonder_swap"] = st(run_daily(b, m, rule))
            VW[m] = (sp, sl, ss)
    open("research/data/ronde36_uitslag.json", "w").write(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    r = main()
    print("A (maand, jaar%/t):")
    for m, v in r["A_maand_1990_2024"].items():
        print(" ", m, {k: (s.get("jaar_pct"), s.get("t")) for k, s in v.items()})
    print("B (broker dag):")
    for m, v in r["B_broker_dag"].items():
        print(" ", m, v["van"], v["tot"])
        for k, s in v.items():
            if isinstance(s, dict) and "alles" in s:
                f = lambda q: (q.get("jaar_pct"), q.get("t"), q.get("PF"), q.get("max_daling_pct"))
                print("    ", k, "≤2020", f(s["t/m_2020"]), "≥2021", f(s["vanaf_2021"]), "alles", f(s["alles"]),
                      "zonder swap", f(s["alles_zonder_swap"]), "GOED" if s["goed_genoeg"] else "")
