"""Winstpercentage vs verwachting — uitstapvarianten naast elkaar (vraag eigenaar 15-12-2026 11:53:
"wat kunnen we doen om de 63% zo dicht mogelijk bij 100% te krijgen? backtest alles meteen").

INFORMATIEF (geen hypothese voor de teller): dezelfde willekeurige instappen (drukke uren, willekeurige richting,
stop 0,3/0,5/0,7%, 0,12 lot, M1 2024-2025) worden met elke uitstapregel afgespeeld. Omdat de instappen willekeurig
zijn, laat dit precies zien wat een UITSTAPREGEL doet met het winstpercentage en met de gemiddelde R — los van
de kwaliteit van de instap. Uitkomsten na kosten (0,32/3650 × prijs).
Gebruik: python research/winrate_varianten.py [aantal]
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
EURUSD = 1.08


class Exit:
    """Eén uitstapregel; step() krijgt elke minuut de candle en geeft R terug bij uitstap, anders None."""
    def __init__(self, name, tp_r=2.0, sl_r=1.0, be_at=None, trail=None, partial_at=None, guard=None):
        self.name, self.tp_r, self.sl_r, self.be_at, self.trail, self.partial_at, self.guard = \
            name, tp_r, sl_r, be_at, trail, partial_at, guard

    def run(self, path, side, e, risk, m5_at):
        sgn = 1 if side == "BUY" else -1
        stop = -self.sl_r                  # in R
        best, banked, frac = 0.0, 0.0, 1.0
        g = ProfitGuard(Database(Path(tempfile.mkdtemp()) / "g.sqlite"), self.guard) if self.guard else None
        for j, b in enumerate(path):
            hi = (b.high - e) * sgn / risk if sgn == 1 else (e - b.low) / risk
            lo = (b.low - e) * sgn / risk if sgn == 1 else (e - b.high) / risk
            cl = (b.close - e) * sgn / risk
            if lo <= stop:                               # stop eerst (voorzichtig)
                return banked + frac * stop
            if hi >= self.tp_r:
                return banked + frac * self.tp_r
            if self.partial_at is not None and frac == 1.0 and hi >= self.partial_at:
                banked, frac = 0.5 * self.partial_at, 0.5
                stop = max(stop, 0.0)
            best = max(best, hi)
            if self.be_at is not None and best >= self.be_at:
                stop = max(stop, 0.0)
            if self.trail is not None and best >= self.trail:
                stop = max(stop, best - self.trail)
            if g is not None:
                prof = cl * risk * 0.12 * 100
                pos = Position(1, side, 0.12, e, 0, 0, 1, "CGB-AI-x", prof)
                if g.check([pos], path[max(0, j - 5):j + 1], m5_at(b.open_utc), EURUSD):
                    return banked + frac * cl
        return banked + frac * cl


def main(n: int = 1500, seed: int = 31) -> int:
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
    m5c = [c.open_utc + timedelta(minutes=5) for c in m5]

    def m5_at(t):
        k = bisect.bisect_right(m5c, t + timedelta(minutes=1))
        return m5[max(0, k - 120):k]
    nyh = raw.index.tz_convert("America/New_York").hour
    starts = [i for i in range(400, len(m1) - 2000) if 2 <= nyh[i] <= 14]
    exits = [Exit("A. Geen regel (stop 1R, doel 2R)"),
             Exit("B. Winstbescherming nu (€50, 30%)", guard={"enabled": True, "drempel_eur": 50, "terugval": 0.30}),
             Exit("C. Winstbescherming €25, 15%", guard={"enabled": True, "drempel_eur": 25, "terugval": 0.15}),
             Exit("D. Stop naar instap na +0,5R", be_at=0.5),
             Exit("E. Meeschuivende stop 0,5R", trail=0.5),
             Exit("F. Halve positie dicht op +1R, rest stop naar instap", partial_at=1.0),
             Exit("G. Klein doel 0,5R, stop 1R", tp_r=0.5),
             Exit("H. Heel klein doel 0,25R, stop 1R", tp_r=0.25),
             Exit("I. Doel 0,25R, stop 3R (bijna altijd 'winst')", tp_r=0.25, sl_r=3.0)]
    res = {x.name: [] for x in exits}
    for _ in range(n):
        i = rnd.choice(starts)
        side = rnd.choice(["BUY", "SELL"])
        e = m1[i].open
        risk = rnd.choice([0.003, 0.005, 0.007]) * e
        end = m1[i].open_utc + timedelta(hours=24)
        j = bisect.bisect_left([c.open_utc for c in m1[i:i + 1500]], end) + i
        path = m1[i:j]
        cost = COST_F * e / risk
        for x in exits:
            res[x.name].append(x.run(path, side, e, risk, m5_at) - cost)
    print(f"{n} willekeurige instappen 2024-2025 (drukke uren), dezelfde instappen voor elke regel, na kosten:\n")
    print(f"{'regel':58s} {'winst%':>7s} {'gem R':>7s} {'grootste verlies':>17s} {'som R':>7s}")
    out = {}
    for name, v in res.items():
        a = np.array(v)
        out[name] = {"winst_pct": round(100 * float((a > 0).mean()), 1), "gem_R": round(float(a.mean()), 3),
                     "min_R": round(float(a.min()), 2), "som_R": round(float(a.sum()), 1)}
        o = out[name]
        print(f"{name:58s} {o['winst_pct']:6.1f}% {o['gem_R']:+7.3f} {o['min_R']:+17.2f} {o['som_R']:+7.1f}")
    import json
    (ROOT / "research" / "data" / "winrate_varianten.json").write_text(json.dumps(out, indent=1, ensure_ascii=False),
                                                                      encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 1500))
