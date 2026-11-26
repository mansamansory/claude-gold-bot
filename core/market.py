"""Onderscheid tussen OPEN markt, GESLOTEN markt, VEROUDERDE data en GEEN VERBINDING.

Handelssessies staan in config in BROKER-SERVERTIJD, precies zoals de broker ze publiceert
(MT5 → symbool → Specificatie → Sessies). Omrekening gebeurt met het GEMETEN serverklok-offset,
dus zomer-/wintertijd van de server vraagt geen handmatige correctie.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from core.timeutil import ensure_utc

OPEN, CLOSED, STALE, DISCONNECTED, CLOCK_UNVERIFIED = (
    "OPEN", "GESLOTEN", "VEROUDERD", "GEEN_VERBINDING", "KLOK_ONGEVERIFIEERD")

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def in_session(now_utc: datetime, offset_s: int, sessions: dict) -> bool:
    """sessions: {"mon": [["01:01","23:59"]], ...} in servertijd. Ontbrekende dag = gesloten."""
    server = ensure_utc(now_utc) + timedelta(seconds=offset_s)
    cur = server.hour * 60 + server.minute
    for start, end in sessions.get(DAYS[server.weekday()], []):
        if _min(start) <= cur < _min(end):
            return True
    return False


def classify(connected: bool, clock_verified: bool, tick_age_s: float | None, max_age_s: float,
             now_utc: datetime, sessions: dict, offset_s: int | None) -> str:
    """offset_s: geverifieerd offset, of het laatst gemeten offset (alleen voor sessie-indeling)."""
    if not connected:
        return DISCONNECTED
    if offset_s is not None and not in_session(now_utc, offset_s, sessions):
        return CLOSED
    if not clock_verified:
        return CLOCK_UNVERIFIED
    if tick_age_s is not None and tick_age_s <= max_age_s:
        return OPEN
    return STALE
