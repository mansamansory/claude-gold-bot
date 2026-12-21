"""Alleen-lezen-schil om het MetaTrader5-pakket (KANTOOR 3 — LIVE-account Fusion Markets, eigenaar 21-12-2026 12:20:
"ABSOLUUT NOG GEEN BESLISSINGEN vanuit de engine, bot of AI — read only").

Alles wat kan handelen of iets kan wijzigen (order_send, order_check, positie sluiten, symbolen aan/uit, inloggen op
een ander account) bestaat in deze schil NIET: aanroepen geeft een PermissionError. Alleen de functies in LEZEN zijn
bereikbaar. Code van kantoor 3 krijgt uitsluitend deze schil, nooit het pakket zelf."""
from __future__ import annotations

LEZEN = frozenset({
    "initialize", "shutdown", "last_error", "version", "terminal_info", "account_info",
    "positions_get", "positions_total", "orders_get", "orders_total",
    "history_deals_get", "history_deals_total", "history_orders_get", "history_orders_total",
    "symbol_info", "symbol_info_tick", "symbols_get", "symbols_total",
    "copy_rates_from_pos", "copy_rates_from", "copy_rates_range",
})
CONSTANTEN_PREFIX = ("TIMEFRAME_", "DEAL_", "ORDER_TYPE_", "POSITION_TYPE_", "ACCOUNT_")


class AlleenLezen:
    def __init__(self, mt5):
        object.__setattr__(self, "_mt5", mt5)

    def __getattr__(self, naam: str):
        if naam in LEZEN or naam.startswith(CONSTANTEN_PREFIX):
            return getattr(self._mt5, naam)
        raise PermissionError(f"KANTOOR 3 is ALLEEN LEZEN: '{naam}' is geblokkeerd (live-account, geen beslissingen).")

    def __setattr__(self, naam, waarde):
        raise PermissionError("KANTOOR 3 is ALLEEN LEZEN.")

    def initialize(self, *a, **kw):
        kw.pop("login", None), kw.pop("password", None), kw.pop("server", None)   # nooit van account wisselen
        return self._mt5.initialize(*a, **kw)
