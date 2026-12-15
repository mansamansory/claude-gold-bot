"""In-memory broker voor tests en droogtraining. Voert NOOIT echte orders uit."""
from __future__ import annotations

import itertools

from core.models import (BUY, AccountInfo, Candle, ClosedTrade, OrderResult, Position,
                         SymbolSpec, Tick)
from core.timeutil import utc_now
from mt5.base import BrokerAdapter

DEFAULT_SPEC = SymbolSpec("XAUUSD", 2, 0.01, 0.01, 1.0, 100, 0.01, 100, 0.01, 0, 1)


class SimBroker(BrokerAdapter):
    def __init__(self, spec: SymbolSpec = DEFAULT_SPEC, equity: float = 10_000, demo: bool = True):
        self.spec = spec
        self.equity = equity
        self.demo = demo
        self.connected = True
        self.clock_verified = True
        self.server_offset = 0
        self._tick: Tick | None = None
        self._candles: dict[str, list[Candle]] = {"M1": [], "M5": [], "M15": []}
        self._pos: dict[int, Position] = {}
        self._closed: dict[int, ClosedTrade] = {}
        self._closed_magic: dict[int, int] = {}
        self._ids = itertools.count(1000)
        self.sent_orders: list[dict] = []
        self.fail_next_order: str | None = None  # "UNKNOWN" of "REJECTED" voor tests
        self.fail_category: str = ""             # categorie bij fail_next_order (bijv. "REQUOTE")
        self.sim_slippage: float = 0.0           # koersverschil tegen de trader bij vulling (USD/eenheid)
        self.sim_fill_ratio: float = 1.0         # < 1 = gedeeltelijke vulling
        self.sim_comment: str | None = None      # broker overschrijft de comment (matching-test)
        self.sim_hide_fill: bool = False         # gevuld, maar antwoord kwijt (UNKNOWN) → alleen via historie te vinden
        self._history: dict[str, dict] = {}      # orderticket → info, voor order_lookup

    def set_tick(self, bid: float, ask: float, t=None):
        t = t or utc_now()
        self._tick = Tick(t, bid, ask, int(t.timestamp() * 1000), utc_now())

    def set_candles(self, tf: str, candles: list[Candle]):
        self._candles[tf] = candles

    def connect(self): return self.connected
    def shutdown(self): pass
    def is_connected(self): return self.connected
    term_alive = False
    def terminal_alive(self): return self.term_alive
    algo_allowed = None
    def algo_trading_allowed(self): return self.algo_allowed

    def account(self):
        return AccountInfo(1, "SIM", "USD", self.equity, self.equity, self.equity, self.demo)

    def symbol_spec(self): return self.spec
    def tick(self): return self._tick
    def candles(self, tf, count): return self._candles.get(tf, [])[-count:]
    def positions(self, magic): return [p for p in self._pos.values() if p.magic == magic]
    def manual_positions(self, bot_magic): return [p for p in self._pos.values() if p.magic != bot_magic]
    def check_margin(self, side, volume):
        mpl = getattr(self, "sim_margin_per_lot", None)
        if mpl and self.account().margin_free < mpl * volume:
            return False, f"Onvoldoende marge (nodig {mpl * volume:.2f}, vrij {self.account().margin_free:.2f})"
        return True, "sim"

    def margin_per_lot(self, side):
        return getattr(self, "sim_margin_per_lot", None)

    def market_order(self, side, volume, sl, tp, magic, comment):
        self.sent_orders.append(dict(side=side, volume=volume, sl=sl, tp=tp, comment=comment))
        req = self._tick.ask if side == BUY else self._tick.bid
        if self.fail_next_order:
            status, self.fail_next_order = self.fail_next_order, None
            return OrderResult(False, status, message="sim fout", req_price=req, category=self.fail_category or status)
        price = round(req + (self.sim_slippage if side == BUY else -self.sim_slippage), 5)
        vol = round(volume * self.sim_fill_ratio, 2)
        tid = next(self._ids)
        self._pos[tid] = Position(tid, side, vol, price, sl, tp, magic,
                                  comment if self.sim_comment is None else self.sim_comment, 0.0, utc_now())
        self._history[tid] = {"state": "FILLED", "position": tid, "volume": vol, "price": price, "comment": comment}
        if self.sim_hide_fill:
            return OrderResult(False, "UNKNOWN", None, message="sim time-out", req_price=req, category="ONBEKEND")
        partial = vol < volume
        return OrderResult(True, "FILLED", tid, price, vol, 10010 if partial else 10009, req_price=req, position=tid,
                           category="PARTIAL" if partial else "DONE", partial=partial,
                           remaining=round(volume - vol, 2))

    def order_lookup(self, client_id, order_ticket=None):
        h = self._history.get(order_ticket) if order_ticket else None
        if h is None:
            h = next((x for x in self._history.values() if x["comment"] == client_id), None)
        return None if h is None else {k: h[k] for k in ("state", "position", "volume", "price")}

    def close_position(self, pos, comment):
        self.sim_close(pos.ticket, self._tick.bid if pos.side == BUY else self._tick.ask, "BOT")
        return OrderResult(True, "FILLED", pos.ticket)

    def modify_sl(self, pos, sl):
        from dataclasses import replace
        if pos.ticket not in self._pos:
            return OrderResult(False, "REJECTED", pos.ticket)
        self._pos[pos.ticket] = replace(self._pos[pos.ticket], sl=sl)
        self.sl_changes = getattr(self, "sl_changes", []) + [(pos.ticket, sl)]
        return OrderResult(True, "MODIFIED", pos.ticket)

    def sim_close(self, ticket: int, price: float, reason: str):
        p = self._pos.pop(ticket)
        sign = 1 if p.side == BUY else -1
        profit = sign * (price - p.price_open) / self.spec.tick_size * self.spec.tick_value * p.volume
        self.equity += profit
        self._closed[ticket] = ClosedTrade(ticket, p.side, p.volume, p.price_open, price, profit,
                                           0.0, 0.0, utc_now(), reason)
        self._closed_magic[ticket] = p.magic

    def closed_trade(self, ticket): return self._closed.get(ticket)

    def closed_position_tickets(self, magic, since_utc):
        return sorted(t for t, c in self._closed.items()
                      if self._closed_magic.get(t) == magic and c.close_utc >= since_utc)
