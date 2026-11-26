"""Onderscheid tussen OPEN markt, GESLOTEN markt, VEROUDERDE data en GEEN VERBINDING."""
from __future__ import annotations

from datetime import datetime

from core.timeutil import ensure_utc

OPEN, CLOSED, STALE, DISCONNECTED, CLOCK_UNVERIFIED = (
    "OPEN", "GESLOTEN", "VEROUDERD", "GEEN_VERBINDING", "KLOK_ONGEVERIFIEERD")


def _minutes(weekday: int, hhmm: str) -> int:
    h, m = hhmm.split(":")
    return weekday * 1440 + int(h) * 60 + int(m)


def in_closed_window(now_utc: datetime, windows: list[dict]) -> bool:
    now_utc = ensure_utc(now_utc)
    cur = now_utc.weekday() * 1440 + now_utc.hour * 60 + now_utc.minute
    for w in windows:
        a = _minutes(w["from_weekday"], w["from_time"])
        b = _minutes(w["to_weekday"], w["to_time"])
        if (a <= b and a <= cur < b) or (a > b and (cur >= a or cur < b)):
            return True
    return False


def classify(connected: bool, clock_verified: bool, tick_age_s: float | None,
             max_age_s: float, now_utc: datetime, closed_windows: list[dict]) -> str:
    if not connected:
        return DISCONNECTED
    if tick_age_s is not None and clock_verified and tick_age_s <= max_age_s:
        return OPEN
    if in_closed_window(now_utc, closed_windows):
        return CLOSED
    if not clock_verified:
        return CLOCK_UNVERIFIED
    return STALE
