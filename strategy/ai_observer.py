"""S1-AI-filter in OBSERVATIEMODUS (fase 6). Pure Python, geen scikit-learn nodig.

Het model (getraind in research/ai_export.py, opgeslagen in models/s1_ai_filter.json) BESLIST NIETS:
bij elke S1-meting wordt alleen vastgelegd of het model 'meedoen' of 'overslaan' zou adviseren.
Vooraf vastgelegd (01-12-2026): evaluatie eind februari 2027 — gem. S1-R op 'meedoen'-dagen vs 'overslaan'-dagen.
Pas als dat verschil vooruit standhoudt (én eigenaar akkoord) mag het ooit invloed krijgen; tot die tijd niet.
Kenmerken = exact die uit research/s1_ai_filter.py (controle in ai_export: verschil < 1e-9).
"""
from __future__ import annotations

import json
import math
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
COST = 0.32 / 3650.0
MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "s1_ai_filter.json"


def srv_date(c_utc):
    """Serverdag van een candle (Pepperstone: servertijd = New York + 7 uur)."""
    return (c_utc.astimezone(NY) + timedelta(hours=7)).date()


def features(d1, h4, now) -> dict | None:
    """Kenmerken voor het S1-blok van de serverdag van `now`, uit afgesloten D1- en H4-candles (UTC)."""
    day = srv_date(now)
    days = {}
    for c in d1:
        sd = srv_date(c.open_utc)
        if sd < day and sd.weekday() < 5:
            days[sd] = c                         # laatste candle per serverdag
    seq = [days[k] for k in sorted(days)]
    if len(seq) < 201:
        return None
    cl = [c.close for c in seq]
    tr = [seq[0].high - seq[0].low] + [max(c.high - c.low, abs(c.high - p.close), abs(c.low - p.close))
                                       for p, c in zip(seq[:-1], seq[1:])]
    last = seq[-1]
    pdy = sorted(days)[-1]
    lo20, hi20 = min(c.low for c in seq[-20:]), max(c.high for c in seq[-20:])
    f = {
        "r1d": cl[-1] / cl[-2] - 1, "r5d": cl[-1] / cl[-6] - 1, "r20d": cl[-1] / cl[-21] - 1,
        "atr_pct": sum(tr[-14:]) / 14 / cl[-1],
        "vol_ratio": (sum(tr[-5:]) / 5) / (sum(tr[-20:]) / 20),
        "trend50": cl[-1] / (sum(cl[-50:]) / 50) - 1, "trend200": cl[-1] / (sum(cl[-200:]) / 200) - 1,
        "pos20": (last.close - lo20) / (hi20 - lo20) if hi20 > lo20 else float("nan"),
    }
    pre = [c for c in h4 if c.open_utc.astimezone(NY).hour == 13 and srv_date(c.open_utc) == pdy]
    s1 = [c for c in h4 if c.open_utc.astimezone(NY).hour == 17 and srv_date(c.open_utc) < day]
    if not pre or not s1:
        return None
    f["prev_h4"] = pre[-1].close / pre[-1].open - 1
    f["prev_s1"] = s1[-1].close / s1[-1].open - 1 - COST
    f["weekday"] = day.weekday()
    if any(isinstance(v, float) and math.isnan(v) for v in f.values()):
        return None
    return f


def predict(spec: dict, x: dict) -> float:
    feats = spec["kenmerken"]
    raw = spec["baseline"]
    for nodes in spec["trees"]:
        i = 0
        while True:
            leaf, fi, thr, miss_left, left, right, val = nodes[i]
            if leaf:
                raw += val
                break
            v = x[feats[fi]]
            if v is None or (isinstance(v, float) and math.isnan(v)):
                i = left if miss_left else right
            else:
                i = left if v <= thr else right
    return 1.0 / (1.0 + math.exp(-raw))


_SPEC = None


def load(path: Path = MODEL_PATH) -> dict | None:
    global _SPEC
    if _SPEC is None and path.exists():
        _SPEC = json.loads(path.read_text())
    return _SPEC


def advise(d1, h4, now) -> tuple[float, bool] | None:
    """(kans, zou_meedoen) of None als model/kenmerken ontbreken. Beslist niets."""
    spec = load()
    if not spec:
        return None
    f = features(d1, h4, now)
    if f is None:
        return None
    p = predict(spec, f)
    return p, p >= spec["drempel"]
