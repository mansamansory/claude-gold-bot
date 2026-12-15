"""Broker-interface. De rest van de bot praat ALLEEN met deze interface, zodat een
andere MT5-broker (of een simulator in tests) zonder herbouw kan worden gebruikt."""
from __future__ import annotations

from abc import ABC, abstractmethod

from core.models import AccountInfo, Candle, ClosedTrade, OrderResult, Position, SymbolSpec, Tick

TIMEFRAMES = {"M1": 60, "M5": 300, "M15": 900, "H1": 3600, "D1": 86400}


class BrokerAdapter(ABC):
    clock_verified: bool = False
    server_offset: int | None = None  # gemeten verschil servertijd - UTC in seconden

    @abstractmethod
    def connect(self) -> bool: ...
    @abstractmethod
    def shutdown(self) -> None: ...
    @abstractmethod
    def is_connected(self) -> bool: ...

    def terminal_alive(self) -> bool:
        """True als de terminal zelf bereikbaar is (alleen de serververbinding is weg). Standaard: onbekend."""
        return False

    def algo_trading_allowed(self) -> bool | None:
        """Knop 'Algo Trading' in MT5 aan? None = onbekend (bijv. simulator zonder instelling)."""
        return None
    @abstractmethod
    def account(self) -> AccountInfo | None: ...
    @abstractmethod
    def symbol_spec(self) -> SymbolSpec | None: ...
    @abstractmethod
    def tick(self) -> Tick | None: ...
    @abstractmethod
    def candles(self, timeframe: str, count: int) -> list[Candle]: ...
    @abstractmethod
    def positions(self, magic: int) -> list[Position]: ...
    @abstractmethod
    def check_margin(self, side: str, volume: float) -> tuple[bool, str]: ...
    @abstractmethod
    def market_order(self, side: str, volume: float, sl: float, tp: float,
                     magic: int, comment: str) -> OrderResult: ...
    @abstractmethod
    def close_position(self, pos: Position, comment: str) -> OrderResult: ...

    def margin_per_lot(self, side: str) -> float | None:
        """Benodigde marge voor 1,0 lot (valuta van het account); None = onbekend (geen margebeperking op maat)."""
        return None

    def modify_sl(self, pos: Position, sl: float) -> OrderResult:
        """Stop-loss van een bestaande positie verplaatsen; standaard niet ondersteund."""
        return OrderResult(False, "UNSUPPORTED", pos.ticket)

    def order_lookup(self, client_id: str, order_ticket: int | None = None) -> dict | None:
        """Verstuurde order terugzoeken bij de broker (actief/historie) op orderticket of comment.
        {state: FILLED/PARTIAL/PENDING/CANCELED/REJECTED/EXPIRED, position, volume, price} of None = onbekend."""
        return None

    def eurusd(self) -> float | None:
        """EURUSD-koers; standaard onbekend (sim/test)."""
        return None
    @abstractmethod
    def closed_trade(self, ticket: int) -> ClosedTrade | None: ...

    def closed_position_tickets(self, magic: int, since_utc) -> list[int] | None:
        """Positietickets van BOTposities (magic) die sinds since_utc (UTC) gesloten zijn, uit de dealhistorie.
        None = onbekend/niet ondersteund (de engine valt dan terug op de orders-tabel)."""
        return None
