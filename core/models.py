"""Gedeelde datamodellen. Alle datetimes zijn tijdzonebewust UTC."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

BUY, SELL, HOLD, CLOSE = "BUY", "SELL", "HOLD", "CLOSE"


@dataclass(frozen=True)
class Candle:
    open_utc: datetime
    open: float
    high: float
    low: float
    close: float
    tick_volume: int = 0


@dataclass(frozen=True)
class Tick:
    time_utc: datetime | None   # brontijd (broker) in UTC; None zolang de klok ongeverifieerd is
    bid: float
    ask: float
    source_epoch_msc: int       # oorspronkelijke brontijdstempel zoals ontvangen
    received_utc: datetime      # ontvangsttijd volgens onze klok

    @property
    def spread(self) -> float:
        return self.ask - self.bid

    @property
    def mid(self) -> float:
        return (self.ask + self.bid) / 2


@dataclass(frozen=True)
class SymbolSpec:
    name: str
    digits: int
    point: float
    tick_size: float
    tick_value: float           # waarde van 1 tick_size beweging per 1.0 lot, in accountvaluta
    contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    stops_level_points: int     # minimale stopafstand in points
    filling_mode: int = 0       # bitmask van MT5 (1=FOK, 2=IOC)


@dataclass(frozen=True)
class AccountInfo:
    login: int
    server: str
    currency: str
    balance: float
    equity: float
    margin_free: float
    is_demo: bool


@dataclass(frozen=True)
class Position:
    ticket: int
    side: str
    volume: float
    price_open: float
    sl: float
    tp: float
    magic: int
    comment: str
    profit: float
    open_utc: datetime | None = None
    swap: float = 0.0


@dataclass
class Signal:
    action: str
    reason: str
    candle_utc: datetime | None = None
    entry_ref: float | None = None
    sl: float | None = None
    tp: float | None = None
    meta: dict = field(default_factory=dict)


@dataclass(frozen=True)
class OrderResult:
    ok: bool
    status: str                 # FILLED / REJECTED / UNKNOWN
    ticket: int | None = None
    price: float | None = None
    volume: float | None = None
    retcode: int | None = None
    message: str = ""
    req_price: float | None = None   # koers (tick) waarmee de order is verstuurd
    position: int | None = None      # positieticket volgens de broker (kan afwijken van het orderticket)
    category: str = ""               # DONE / PARTIAL / REQUOTE / PRICE_CHANGED / PRICE_OFF / NO_MONEY / ... (zie mt5_adapter)
    partial: bool = False            # gedeeltelijk gevuld (TRADE_RETCODE_DONE_PARTIAL)
    remaining: float | None = None   # niet-uitgevoerd restvolume (lot) bij gedeeltelijke vulling/sluiting


def signed_slippage(side: str, req_price: float | None, filled_price: float | None) -> float | None:
    """Slippage in USD per eenheid (XAUUSD-koerspunten), met teken TEGEN de trader: positief = slechter.
    BUY: gevuld boven gevraagd = slechter; SELL: gevuld onder gevraagd = slechter. None als een prijs ontbreekt."""
    if not req_price or not filled_price:
        return None
    d = filled_price - req_price if side == BUY else req_price - filled_price
    return round(d, 5)


@dataclass(frozen=True)
class ClosedTrade:
    ticket: int
    side: str
    volume: float
    price_open: float
    price_close: float
    profit: float
    commission: float
    swap: float
    close_utc: datetime
    close_reason: str = ""      # SL / TP / BOT / ONBEKEND
