"""Meet de voorspellende waarde van candlepatronen op echte data, NA kosten.

Per patroon en tijdframe: na de close van het patroon instappen in de richting van het patroon
(bullish → BUY, bearish → SELL) en na N candles uitstappen. Resultaat in USD per ounce, minus
kosten (spread + slippage + commissie omgerekend). Vergelijkt met een willekeurige instap
(basislijn) in dezelfde richting, zodat trend-drift (goud steeg sterk) niet als 'voorsprong' telt.
Ook gemeten met trendcontext: patroon tegen of mee met EMA50.
Gebruik: python -m research.pattern_study data/history_XAUUSD_M1.csv [ontwikkeling|validatie|test]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from backtest.engine import load_csv, resample
from strategy.candles import PATTERNS
from strategy.indicators import ema

COST_USD = 0.20 + 0.05 + 0.07  # spread 20 pnt + slippage 5 pnt + commissie 7 USD/lot = 0,07 USD/oz


def stats(xs: list[float]) -> dict:
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "gem": round(m, 3), "t": round(m / (sd / math.sqrt(n)), 2) if sd else 0.0,
            "win%": round(100 * sum(1 for x in xs if x > 0) / n, 1)}


def study(c, horizons=(3, 6, 12)):
    closes = [x.close for x in c]
    e50 = ema(closes, 50)
    res = {}
    for name, f in PATTERNS.items():
        for h in horizons:
            for ctx in ("alle", "met_trend", "tegen_trend"):
                buy, sell = [], []
                for i in range(51, len(c) - h):
                    d = f(c, i)
                    if not d:
                        continue
                    trend = 1 if closes[i] > e50[i] else -1
                    if ctx == "met_trend" and d != trend:
                        continue
                    if ctx == "tegen_trend" and d == trend:
                        continue
                    move = (closes[i + h] - closes[i]) * d - COST_USD
                    (buy if d > 0 else sell).append(move)
                res[f"{name}|h{h}|{ctx}|BUY"] = stats(buy)
                res[f"{name}|h{h}|{ctx}|SELL"] = stats(sell)
    for h in horizons:  # basislijn: elke candle
        b = [(closes[i + h] - closes[i]) - COST_USD for i in range(51, len(c) - h)]
        s = [(closes[i] - closes[i + h]) - COST_USD for i in range(51, len(c) - h)]
        res[f"BASIS|h{h}|alle|BUY"] = stats(b)
        res[f"BASIS|h{h}|alle|SELL"] = stats(s)
    return res


def main():
    m1 = load_csv(Path(sys.argv[1]))
    part = sys.argv[2] if len(sys.argv) > 2 else "ontwikkeling"
    n = len(m1)
    sl = {"ontwikkeling": m1[:int(n * .6)], "validatie": m1[int(n * .6):int(n * .8)], "test": m1[int(n * .8):]}[part]
    out = {}
    for tf, sec in (("M5", 300), ("M15", 900), ("H1", 3600)):
        out[tf] = study(resample(sl, sec))
    Path("reports").mkdir(exist_ok=True)
    Path(f"reports/pattern_study_{part}.json").write_text(json.dumps(out, indent=1))
    for tf, r in out.items():
        best = sorted(((k, v) for k, v in r.items() if v.get("n", 0) >= 100), key=lambda kv: -kv[1]["t"])[:8]
        print(f"\n== {tf} ({part}) — beste 8 op t-waarde (n≥100), USD/oz na kosten")
        for k, v in best:
            print(f"  {k:45s} n={v['n']:5d} gem={v['gem']:+.3f} win={v['win%']:5.1f}% t={v['t']:+.2f}")
        for h in (3, 6, 12):
            print(f"  basis h{h}: BUY {r[f'BASIS|h{h}|alle|BUY']}  SELL {r[f'BASIS|h{h}|alle|SELL']}")


if __name__ == "__main__":
    main()
