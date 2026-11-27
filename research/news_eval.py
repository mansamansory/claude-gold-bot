"""Route 1 — meet of het nieuwssentiment (verzameld door de live bot) de goudkoers voorspelt.

Per uur: gemiddelde sentimentscore van de koppen in dat uur (alleen koppen met score ≠ 0).
Daarna: wat deed goud in het VOLGENDE uur / de volgende 4 uur? (Geen look-ahead: sentiment van uur t,
rendement vanaf het einde van uur t.) Vergelijking: rendement na positief vs. negatief sentiment,
correlatie, en een eenvoudige regel 'volg het sentiment' na kosten.

Gebruik: python -m research.news_eval data/bot.sqlite data/history_XAUUSD_M1.csv
Eerlijkheid: met weinig weken data is elk resultaat onzeker; de t-waarde staat er altijd bij.
"""
from __future__ import annotations

import math
import sqlite3
import sys

import pandas as pd

COST_USD = 0.32


def hourly_sentiment(db_path: str) -> pd.Series:
    con = sqlite3.connect(db_path)
    d = pd.read_sql("SELECT time_utc, score FROM news WHERE score != 0", con, parse_dates=["time_utc"])
    if d.empty:
        return pd.Series(dtype=float)
    d["time_utc"] = pd.to_datetime(d.time_utc, utc=True)
    return d.set_index("time_utc").score.resample("1h").mean().dropna()


def evaluate(sent: pd.Series, m1: pd.DataFrame) -> dict:
    close = m1.close.resample("1h").last().dropna()
    out = {"uren_met_sentiment": int(len(sent))}
    for h in (1, 4):
        fwd = (close.shift(-h) - close)        # vanaf einde van het uur (index = begin uur → +1 uur)
        fwd = fwd.shift(-1)
        j = pd.concat([sent.rename("s"), fwd.rename("r")], axis=1).dropna()
        if len(j) < 10:
            out[f"h{h}"] = {"n": len(j), "oordeel": "te weinig data"}
            continue
        follow = (j.s.apply(lambda x: 1 if x > 0 else -1) * j.r) - COST_USD
        m, sd = follow.mean(), follow.std(ddof=1)
        out[f"h{h}"] = {
            "n": int(len(j)),
            "correlatie": round(float(j.s.corr(j.r)), 3),
            "rendement_na_positief": round(float(j.r[j.s > 0].mean()), 3),
            "rendement_na_negatief": round(float(j.r[j.s < 0].mean()), 3),
            "volg_sentiment_gem_usd_na_kosten": round(float(m), 3),
            "t": round(float(m / (sd / math.sqrt(len(follow)))), 2) if sd else 0.0,
        }
    return out


def main():
    sent = hourly_sentiment(sys.argv[1])
    m1 = pd.read_csv(sys.argv[2], parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    res = evaluate(sent, m1)
    for k, v in res.items():
        print(k, v)


if __name__ == "__main__":
    main()
