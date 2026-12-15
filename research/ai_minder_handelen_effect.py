"""Effect 'AI minder en langer handelen' (besluit eigenaar 15-12-2026) — INFORMATIEF, geen hypothese.
Dezelfde 6.819 instapvoorstellen zonder voorsprong als ai_meerdere_posities_effect (2024-2025, elk kwartier 02-14 NY,
kans 25%, 'koppige' en willekeurige richting), met winststop. Varianten:
 A huidige AI-mix stop 0,3/0,5/0,7%   B minimaal 0,5% (klein→middel)   C B + 60 min pauze na een verlies.
Max 1 positie tegelijk, 2% risico. Gemeten: trades, R per trade, kosten als deel van het risico, weken tot −15%."""
from __future__ import annotations

import random

import numpy as np
import pandas as pd

from research.ai_meerdere_posities_effect import COST_F, SRC, outcome


def run(O, H, L, C, idx, slots, sticky, stops, cooldown):
    rnd = random.Random(7)
    side, free, last_loss, eq, peak, maxdd = 1, 0, None, 100.0, 100.0, 0.0
    rs, costs, stop_week = [], [], None
    for i in slots:
        if rnd.random() >= 0.25:
            continue
        side = side if rnd.random() < sticky else -side
        rf = rnd.choice([0.003, 0.005, 0.007])
        rf = max(rf, stops)
        if i < free:
            continue
        if cooldown and last_loss is not None and idx[i] - last_loss < pd.Timedelta("60min"):
            continue
        r, ex = outcome(O, H, L, C, int(i), side, rf)
        rs.append(r)
        costs.append(COST_F / rf)
        eq += 2 * r
        peak = max(peak, eq)
        maxdd = max(maxdd, peak - eq)
        if stop_week is None and eq <= 85:
            stop_week = round((idx[i] - idx[slots[0]]).days / 7, 1)
        if r < 0:
            last_loss = idx[ex]
        free = ex + 1
    rs = np.array(rs)
    return {"trades": len(rs), "R_per_trade": round(float(rs.mean()), 3), "kosten_R_per_trade": round(float(np.mean(costs)), 3),
            "totaal_R": round(float(rs.sum()), 1), "max_daling_pct": round(maxdd, 1), "weken_tot_min15": stop_week}


def main():
    raw = pd.read_csv(SRC, usecols=["open_utc", "open", "high", "low", "close"])
    raw["open_utc"] = pd.to_datetime(raw["open_utc"], utc=True)
    raw = raw.set_index("open_utc").sort_index()
    raw = raw[(raw.index >= "2024-01-01") & (raw.index < "2026-01-01")]
    O, H, L, C = (raw[k].values for k in ("open", "high", "low", "close"))
    ny = raw.index.tz_convert("America/New_York")
    slots = np.flatnonzero((ny.minute % 15 == 2) & (ny.hour >= 2) & (ny.hour <= 14) & (ny.weekday < 5))
    for label, sticky in (("willekeurige richting", 0.5), ("koppige richting (85% zelfde)", 0.85)):
        print(f"\n{label}")
        for name, st, cd in (("A huidig (0,3/0,5/0,7%)", 0.0, False), ("B minimaal 0,5%", 0.005, False),
                             ("C minimaal 0,5% + 60 min pauze na verlies", 0.005, True)):
            print(f"  {name:44s}", run(O, H, L, C, raw.index, slots, sticky, st, cd))


if __name__ == "__main__":
    main()
