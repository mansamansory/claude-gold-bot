"""Historische controle van het BTC-EUR-adviesmodel (crypto/btc_advisor.py) — exact dezelfde regels.

Gebruik: python -m research.btc_backtest data/crypto_BTC-EUR_4h.csv data/crypto_BTC-EUR_1d.csv
Loopt candle voor candle (alleen afgesloten data), één signaal tegelijk, uitkomst via evaluate().
Split 60/20/20 chronologisch. Kosten-aanname 0,25% per kant. Rapport: reports/btc_backtest.json.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import timedelta
from pathlib import Path

import pandas as pd

from crypto.btc_advisor import H4, MAX_BARS, Bar, analyze, evaluate, result_r


def load(path) -> list[Bar]:
    d = pd.read_csv(path, parse_dates=["open_utc"]).sort_values("open_utc")
    return [Bar(t.to_pydatetime(), o, h, l, c) for t, o, h, l, c in zip(d.open_utc, d.open, d.high, d.low, d.close)]


def st(r):
    n = len(r)
    if n < 2:
        return {"n": n}
    m = sum(r) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in r) / (n - 1))
    gw, gl = sum(x for x in r if x > 0), -sum(x for x in r if x <= 0)
    return {"n": n, "gem_R": round(m, 3), "t": round(m / (sd / math.sqrt(n)), 2) if sd else 0,
            "PF": round(gw / gl, 2) if gl else None, "winrate": round(100 * sum(x > 0 for x in r) / n, 1),
            "totaal_R": round(sum(r), 1)}


def run(h4: list[Bar], d1: list[Bar]) -> dict:
    trades, i, j = [], 260, 0
    while i < len(h4):
        now = h4[i].t + H4
        while j < len(d1) and d1[j].t + timedelta(days=1) <= now:
            j += 1
        a = analyze(h4[max(0, i - 299): i + 1], d1[max(0, j - 260): j])
        if a.action in ("BUY", "SELL"):
            res = evaluate(a.action, a.price, a.sl, a.tp1, a.tp2, h4[i + 1: i + 1 + MAX_BARS])
            if res is None:
                break  # loopt nog aan het einde van de data
            outcome, b, px, _ = res
            trades.append((a.bar_utc, a.action, outcome, result_r(a.action, a.price, px, abs(a.price - a.sl))))
            i = h4.index(b) + 1
            continue
        i += 1
    n = len(trades)
    parts = {"ontwikkeling": trades[: int(n * .6)], "validatie": trades[int(n * .6): int(n * .8)], "test": trades[int(n * .8):]}
    out = {"periode": [str(h4[0].t.date()), str(h4[-1].t.date())], "alle": st([t[3] for t in trades])}
    for k, v in parts.items():
        out[k] = st([t[3] for t in v])
    for side in ("BUY", "SELL"):
        out[side] = st([t[3] for t in trades if t[1] == side])
    out["uitkomsten"] = {o: sum(1 for t in trades if t[2] == o) for o in {t[2] for t in trades}}
    return out


def main():
    out = run(load(sys.argv[1]), load(sys.argv[2]))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/btc_backtest.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
