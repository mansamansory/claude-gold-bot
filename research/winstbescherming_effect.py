"""Effect van de winstbescherming (regel eigenaar 15-12-2026) — INFORMATIEF, geen hypothese voor de teller.

Vraag: kost de regel geld of levert hij iets op, vergeleken met gewoon laten lopen tot stop/doel/24 u?
Opzet: willekeurige AI-achtige trades (instap op een willekeurige minuut in drukke uren, willekeurige richting,
stop 0,3% / 0,5% / 0,7%, doel 2× de stop, 0,12 lot), op M1 2024-2025. Elke trade twee keer afgespeeld:
zonder regel en mét de echte ProfitGuard-code (€50 netto, EURUSD 1,08). Uitkomst in R, na kosten.
Gebruik: python research/winstbescherming_effect.py [aantal]
"""
from __future__ import annotations

import bisect
import random
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.models import Candle, Position  # noqa: E402
from data.db import Database  # noqa: E402
from strategy.winstbescherming import ProfitGuard  # noqa: E402

SRC = Path("/home/claude/data_in/ft_XAUUSD_M1.csv")
COST_F = 0.32 / 3650


def main(n: int = 600, seed: int = 21) -> int:
    rnd = random.Random(seed)
    raw = pd.read_csv(SRC, usecols=["open_utc", "open", "high", "low", "close"])
    raw["open_utc"] = pd.to_datetime(raw["open_utc"], utc=True)
    raw = raw.set_index("open_utc").sort_index()
    raw = raw[(raw.index >= "2024-01-01") & (raw.index < "2026-01-01")]
    m1 = [Candle(t.to_pydatetime(), o, h, l, c, 0) for t, o, h, l, c in
          zip(raw.index, raw["open"], raw["high"], raw["low"], raw["close"])]
    m5df = raw.resample("5min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    m5 = [Candle(t.to_pydatetime(), o, h, l, c, 0) for t, o, h, l, c in
          zip(m5df.index, m5df["open"], m5df["high"], m5df["low"], m5df["close"])]
    m5_close = [c.open_utc + timedelta(minutes=5) for c in m5]
    ny_hours = raw.index.tz_convert("America/New_York").hour
    starts = [i for i in range(400, len(m1) - 2000) if 2 <= ny_hours[i] <= 14]
    plain, guarded, closes = [], [], 0
    for k in range(n):
        i = rnd.choice(starts)
        side = rnd.choice(["BUY", "SELL"])
        sgn = 1 if side == "BUY" else -1
        e = m1[i].open
        risk = rnd.choice([0.003, 0.005, 0.007]) * e
        sl, tp = e - sgn * risk, e + sgn * 2 * risk
        end = m1[i].open_utc + timedelta(hours=24)
        g = ProfitGuard(Database(Path(tempfile.mkdtemp()) / "g.sqlite"), {"enabled": True, "drempel_eur": 50, "terugval": 0.3})
        res_plain = res_guard = None
        j = i
        while j < len(m1) and m1[j].open_utc < end:
            b = m1[j]
            hit_sl = (b.low <= sl) if side == "BUY" else (b.high >= sl)
            hit_tp = (b.high >= tp) if side == "BUY" else (b.low <= tp)
            if hit_sl or hit_tp:
                r = -1.0 if hit_sl else 2.0
                res_plain = r if res_plain is None else res_plain
                res_guard = r if res_guard is None else res_guard
                break
            if res_guard is None:
                prof = (b.close - e) * sgn * 0.12 * 100
                pos = Position(1, side, 0.12, e, sl, tp, 1, "CGB-AI-x", prof)
                now = b.open_utc + timedelta(minutes=1)
                w5 = m5[max(0, bisect.bisect_right(m5_close, now) - 120):bisect.bisect_right(m5_close, now)]
                if g.check([pos], m1[j - 5:j + 1], w5, 1.08):
                    res_guard = (b.close - e) * sgn / risk
                    closes += 1
            j += 1
        if res_plain is None:
            last = m1[min(j, len(m1) - 1)].close
            res_plain = (last - e) * sgn / risk
            if res_guard is None:
                res_guard = res_plain
        cost = COST_F * e / risk
        plain.append(res_plain - cost)
        guarded.append(res_guard - cost)
    p, q = np.array(plain), np.array(guarded)
    d = q - p
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if d.std(ddof=1) > 0 else 0
    print(f"{n} willekeurige trades 2024-2025, regel greep {closes}× in ({100 * closes / n:.0f}%)")
    print(f"  zonder regel: gem {p.mean():+.3f} R · winst {100 * (p > 0).mean():.0f}%")
    print(f"  mét regel:    gem {q.mean():+.3f} R · winst {100 * (q > 0).mean():.0f}%")
    print(f"  verschil:     {d.mean():+.3f} R per trade (t {t:+.2f}) — informatief, willekeurige instappen")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 600))
