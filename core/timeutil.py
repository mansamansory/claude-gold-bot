"""Centrale tijdmodule — de ENIGE plek in de bot waar tijdzones worden behandeld.

Regels:
* Intern is alles een tijdzonebewuste datetime in UTC (of een UTC-unix-timestamp).
* Europe/Amsterdam wordt alleen gebruikt voor presentatie (Telegram, rapporten).
* Geen hardcoded offsets. Het verschil tussen MT5-servertijdstempels en echte UTC
  wordt GEMETEN (ServerClock) en pas gebruikt als het meerdere keren consistent is.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc
NL_TZ = ZoneInfo("Europe/Amsterdam")
NY_TZ = ZoneInfo("America/New_York")


class ClockNotVerified(RuntimeError):
    """Het serverklok-offset is (nog) niet betrouwbaar vastgesteld."""


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_epoch() -> float:
    return time.time()


def from_unix(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, UTC)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("Naieve datetime geweigerd: gebruik altijd tijdzonebewuste UTC")
    return dt.astimezone(UTC)


def to_unix(dt: datetime) -> float:
    return ensure_utc(dt).timestamp()


def iso(dt: datetime) -> str:
    return ensure_utc(dt).isoformat()


def parse_iso(s: str) -> datetime:
    return ensure_utc(datetime.fromisoformat(s))


def to_nl(dt: datetime) -> datetime:
    return ensure_utc(dt).astimezone(NL_TZ)


def fmt_nl(dt: datetime) -> str:
    """Presentatie voor de gebruiker, inclusief zomer-/wintertijd."""
    return to_nl(dt).strftime("%d-%m-%Y %H:%M:%S %Z")


class ServerClock:
    """Meet het verschil tussen MT5-servertijdstempels en echte UTC.

    De MetaTrader5 Python-API levert tijden als epoch-seconden. In de praktijk coderen
    veel brokers daarin hun SERVERtijd (bijv. UTC+2/UTC+3), niet echte UTC. We nemen
    niets aan: zodra er een NIEUWE tick binnenkomt (servertijd schuift op), is die tick
    hooguit één pollinterval oud. Het verschil met de systeem-UTC-klok wordt afgerond op
    15 minuten (elke echte tijdzone is daar een veelvoud van). Pas na `required_samples`
    identieke metingen is het offset geverifieerd. Verandert het (zomertijd op de
    server), dan vervalt de verificatie tot het nieuwe offset bevestigd is.

    Voorwaarde: de systeemklok van de Windows-machine is via NTP gesynchroniseerd.
    """

    GRANULARITY = 900  # 15 minuten

    def __init__(self, required_samples: int = 3, max_residual_s: float = 120.0):
        self.required_samples = required_samples
        self.max_residual_s = max_residual_s
        self._last_server_epoch: float | None = None
        self._samples: list[int] = []
        self._verified: int | None = None
        self._last_confirmed: int | None = None
        self.changes = 0  # aantal bevestigde offsetwijzigingen (bv. zomertijd)

    def observe(self, server_epoch: float, utc_epoch_now: float) -> bool:
        """Verwerk één tick-observatie. Geeft True als het een geldige meting was."""
        fresh = self._last_server_epoch is not None and server_epoch > self._last_server_epoch
        self._last_server_epoch = server_epoch
        if not fresh:
            return False
        diff = server_epoch - utc_epoch_now
        rounded = int(round(diff / self.GRANULARITY) * self.GRANULARITY)
        if abs(diff - rounded) > self.max_residual_s:
            return False  # systeemklok of tick niet betrouwbaar genoeg
        self._samples.append(rounded)
        self._samples = self._samples[-self.required_samples:]
        if len(self._samples) == self.required_samples and len(set(self._samples)) == 1:
            if self._last_confirmed is not None and self._last_confirmed != rounded:
                self.changes += 1
            self._verified = self._last_confirmed = rounded
        elif self._verified is not None and rounded != self._verified:
            self._verified = None  # mogelijke offsetwijziging: eerst opnieuw bevestigen
        return True

    @property
    def verified(self) -> bool:
        return self._verified is not None

    @property
    def offset_seconds(self) -> int | None:
        return self._verified

    def server_to_utc(self, server_epoch: float) -> datetime:
        if self._verified is None:
            raise ClockNotVerified("Serverklok-offset nog niet geverifieerd")
        return from_unix(server_epoch - self._verified)


# --- Servertijdregel van de broker (voor HISTORISCHE data) ------------------------------
# Live meten we het offset (ServerClock). Voor historie kan dat niet: daarvoor gebruiken we
# de door de broker GEDOCUMENTEERDE regel. Pepperstone: server = GMT+3 tijdens Amerikaanse
# zomertijd en GMT+2 daarbuiten, d.w.z. servertijd = New Yorkse tijd + 7 uur.
# Live wordt deze regel gecontroleerd tegen het gemeten offset (zie MT5Adapter).

def ny_close_offset(utc_dt: datetime) -> int:
    """Serveroffset in seconden volgens de regel 'New York + 7 uur' op een UTC-moment."""
    return int(ensure_utc(utc_dt).astimezone(NY_TZ).utcoffset().total_seconds()) + 7 * 3600


def server_epoch_to_utc_ny_close(server_epoch: float) -> datetime:
    for off in (10800, 7200):
        cand = from_unix(server_epoch - off)
        if ny_close_offset(cand) == off:
            return cand
    raise ValueError(f"Servertijd {server_epoch} valt in een DST-overgang (geen markt open)")
