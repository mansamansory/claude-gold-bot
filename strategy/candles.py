"""Candlestick-patronen — objectieve definities (alleen afgeronde candles, geen look-ahead).

Basisbegrippen:
* Bullish candle: close > open (kopers wonnen de periode). Bearish: close < open.
* Body = |close − open|; bovenwick = high − max(open, close); onderwick = min(open, close) − low.
* Een patroon zegt alleen iets in CONTEXT (trend, niveau); daarom meet research/pattern_study.py
  per patroon wat goud daarna werkelijk deed, inclusief kosten, in plaats van het aan te nemen.

Elke detector krijgt de lijst candles en index i (de LAATSTE candle van het patroon) en geeft
+1 (bullish), −1 (bearish) of 0.
"""
from __future__ import annotations

from core.models import Candle


def _body(c: Candle) -> float:
    return abs(c.close - c.open)


def _range(c: Candle) -> float:
    return max(c.high - c.low, 1e-9)


def _upper(c: Candle) -> float:
    return c.high - max(c.open, c.close)


def _lower(c: Candle) -> float:
    return min(c.open, c.close) - c.low


def _bull(c: Candle) -> bool:
    return c.close > c.open


def _bear(c: Candle) -> bool:
    return c.close < c.open


def engulfing(c: list[Candle], i: int) -> int:
    if i < 1:
        return 0
    a, b = c[i - 1], c[i]
    if _bear(a) and _bull(b) and b.close >= a.open and b.open <= a.close and _body(b) > _body(a):
        return 1
    if _bull(a) and _bear(b) and b.close <= a.open and b.open >= a.close and _body(b) > _body(a):
        return -1
    return 0


def hammer(c: list[Candle], i: int) -> int:
    """Hammer/pin bar onder: lange onderwick (≥2× body, ≥60% range), kleine bovenwick."""
    x = c[i]
    if _lower(x) >= 2 * _body(x) and _lower(x) >= 0.6 * _range(x) and _upper(x) <= 0.15 * _range(x):
        return 1
    return 0


def shooting_star(c: list[Candle], i: int) -> int:
    x = c[i]
    if _upper(x) >= 2 * _body(x) and _upper(x) >= 0.6 * _range(x) and _lower(x) <= 0.15 * _range(x):
        return -1
    return 0


def doji(c: list[Candle], i: int) -> int:
    """Doji = besluiteloosheid (body ≤ 10% van range). Richting: 0 → apart gemeten als 'neutraal'."""
    return 0


def is_doji(c: list[Candle], i: int) -> bool:
    return _body(c[i]) <= 0.1 * _range(c[i])


def inside_bar(c: list[Candle], i: int) -> bool:
    return i >= 1 and c[i].high < c[i - 1].high and c[i].low > c[i - 1].low


def morning_evening_star(c: list[Candle], i: int) -> int:
    if i < 2:
        return 0
    a, m, b = c[i - 2], c[i - 1], c[i]
    small = _body(m) <= 0.3 * _body(a) if _body(a) > 0 else False
    if _bear(a) and small and _bull(b) and b.close > (a.open + a.close) / 2:
        return 1
    if _bull(a) and small and _bear(b) and b.close < (a.open + a.close) / 2:
        return -1
    return 0


def three_soldiers_crows(c: list[Candle], i: int) -> int:
    if i < 2:
        return 0
    s = c[i - 2:i + 1]
    strong = all(_body(x) >= 0.6 * _range(x) for x in s)
    if strong and all(_bull(x) for x in s) and s[0].close < s[1].close < s[2].close:
        return 1
    if strong and all(_bear(x) for x in s) and s[0].close > s[1].close > s[2].close:
        return -1
    return 0


def marubozu(c: list[Candle], i: int) -> int:
    x = c[i]
    if _body(x) >= 0.9 * _range(x):
        return 1 if _bull(x) else -1 if _bear(x) else 0
    return 0


PATTERNS = {
    "engulfing": engulfing,
    "hammer": hammer,
    "shooting_star": shooting_star,
    "morning_evening_star": morning_evening_star,
    "three_soldiers_crows": three_soldiers_crows,
    "marubozu": marubozu,
}


def detect_all(c: list[Candle], i: int) -> dict[str, int]:
    """Alle richtinggevende patronen op candle i (alleen de niet-nul uitkomsten)."""
    out = {k: f(c, i) for k, f in PATTERNS.items()}
    return {k: v for k, v in out.items() if v}
