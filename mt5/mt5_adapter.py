"""Koppeling met MetaTrader 5 via de officiële MetaTrader5 Python-package (alleen Windows).

Alle brokertijdstempels gaan via ServerClock (core/timeutil.py) naar UTC.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from core.models import (BUY, SELL, AccountInfo, Candle, ClosedTrade, OrderResult, Position,
                         SymbolSpec, Tick)
from core.timeutil import ServerClock, from_unix, ny_close_offset, server_epoch_to_utc_ny_close, utc_now
from mt5.base import BrokerAdapter

log = logging.getLogger("cgb.mt5")

# Vaste MQL5-waarden (gebruikt als de package een constante niet levert, bijv. in tests met een nep-module).
RETCODES = {
    "TRADE_RETCODE_REQUOTE": 10004, "TRADE_RETCODE_REJECT": 10006, "TRADE_RETCODE_CANCEL": 10007,
    "TRADE_RETCODE_PLACED": 10008, "TRADE_RETCODE_DONE": 10009, "TRADE_RETCODE_DONE_PARTIAL": 10010,
    "TRADE_RETCODE_ERROR": 10011, "TRADE_RETCODE_TIMEOUT": 10012, "TRADE_RETCODE_INVALID": 10013,
    "TRADE_RETCODE_INVALID_VOLUME": 10014, "TRADE_RETCODE_INVALID_PRICE": 10015, "TRADE_RETCODE_INVALID_STOPS": 10016,
    "TRADE_RETCODE_TRADE_DISABLED": 10017, "TRADE_RETCODE_MARKET_CLOSED": 10018, "TRADE_RETCODE_NO_MONEY": 10019,
    "TRADE_RETCODE_PRICE_CHANGED": 10020, "TRADE_RETCODE_PRICE_OFF": 10021, "TRADE_RETCODE_TOO_MANY_REQUESTS": 10024,
    "TRADE_RETCODE_CONNECTION": 10031, "TRADE_RETCODE_INVALID_FILL": 10030, "TRADE_RETCODE_LIMIT_VOLUME": 10034,
    "SYMBOL_TRADE_EXECUTION_REQUEST": 0, "SYMBOL_TRADE_EXECUTION_INSTANT": 1,
    "SYMBOL_TRADE_EXECUTION_MARKET": 2, "SYMBOL_TRADE_EXECUTION_EXCHANGE": 3,
    "ORDER_STATE_STARTED": 0, "ORDER_STATE_PLACED": 1, "ORDER_STATE_CANCELED": 2, "ORDER_STATE_PARTIAL": 3,
    "ORDER_STATE_FILLED": 4, "ORDER_STATE_REJECTED": 5, "ORDER_STATE_EXPIRED": 6, "DEAL_ENTRY_IN": 0,
}
RETCODE_CATEGORIES = {
    "DONE": ("TRADE_RETCODE_DONE",),
    "PARTIAL": ("TRADE_RETCODE_DONE_PARTIAL",),
    "PLACED": ("TRADE_RETCODE_PLACED",),
    "REQUOTE": ("TRADE_RETCODE_REQUOTE",),
    "PRICE_CHANGED": ("TRADE_RETCODE_PRICE_CHANGED",),
    "PRICE_OFF": ("TRADE_RETCODE_PRICE_OFF",),
    "ONBEKEND": ("TRADE_RETCODE_TIMEOUT", "TRADE_RETCODE_CONNECTION"),
    "NO_MONEY": ("TRADE_RETCODE_NO_MONEY",),
    "INVALID_STOPS": ("TRADE_RETCODE_INVALID_STOPS",),
    "MARKET_CLOSED": ("TRADE_RETCODE_MARKET_CLOSED", "TRADE_RETCODE_TRADE_DISABLED"),
    "INVALID_FILL": ("TRADE_RETCODE_INVALID_FILL",),
    "INVALID": ("TRADE_RETCODE_INVALID", "TRADE_RETCODE_INVALID_VOLUME", "TRADE_RETCODE_INVALID_PRICE",
                "TRADE_RETCODE_LIMIT_VOLUME"),
    "REJECT": ("TRADE_RETCODE_REJECT", "TRADE_RETCODE_CANCEL", "TRADE_RETCODE_ERROR",
               "TRADE_RETCODE_TOO_MANY_REQUESTS"),
}


class MT5Adapter(BrokerAdapter):
    def __init__(self, secrets: dict, broker_cfg: dict, clock_samples: int = 3):
        import MetaTrader5 as mt5  # pragma: no cover - alleen beschikbaar op Windows
        self.mt5 = mt5
        self.s = secrets
        self.symbol = broker_cfg["symbol"]
        self.deviation = broker_cfg["max_deviation_points"]
        self.terminal_path = broker_cfg.get("terminal_path", "")
        self.time_rule = broker_cfg.get("server_time_rule", "")
        self.last_error = ""
        self._fill_ok: int | None = None      # vulwijze die de broker aantoonbaar accepteerde
        self.clock = ServerClock(required_samples=clock_samples)
        self._tf = {"M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15,
                    "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4, "D1": mt5.TIMEFRAME_D1}

    # ---------- verbinding ----------
    def connect(self) -> bool:
        # Altijd een expliciete terminal: op deze pc draaien meerdere MT5-terminals (o.a. van
        # een ander project). Zonder pad kiest de package zelf een terminal — dat is verboden.
        path = self.s.get("MT5_PATH") or self.terminal_path
        if not path:
            self.last_error = "Geen terminal_path ingesteld; verbinden geweigerd"
            log.error(self.last_error)
            return False
        kw = {"path": path}
        if self.s.get("MT5_LOGIN"):
            kw.update(login=int(self.s["MT5_LOGIN"]), password=self.s.get("MT5_PASSWORD", ""),
                      server=self.s.get("MT5_SERVER", ""))
        if not self.mt5.initialize(**kw):
            self.last_error = f"MT5 initialize mislukt: {self.mt5.last_error()}"
            log.error(self.last_error)
            return False
        ti, ai = self.mt5.terminal_info(), self.mt5.account_info()
        if ti is None or Path(ti.path).resolve() != Path(path).resolve().parent:
            self.last_error = f"Verbonden met verkeerde terminal ({ti.path if ti else '?'}); gestopt"
            log.error(self.last_error)
            self.mt5.shutdown()
            return False
        if self.s.get("MT5_LOGIN") and (ai is None or ai.login != int(self.s["MT5_LOGIN"])):
            self.last_error = f"Ingelogd account ({ai.login if ai else '?'}) is niet MT5_LOGIN; gestopt"
            log.error(self.last_error)
            self.mt5.shutdown()
            return False
        if not self.mt5.symbol_select(self.symbol, True):
            log.error("Symbool %s niet beschikbaar: %s", self.symbol, self.mt5.last_error())
            return False
        return True

    def shutdown(self) -> None:
        self.mt5.shutdown()

    def is_connected(self) -> bool:
        ti = self.mt5.terminal_info()
        return bool(ti and ti.connected)

    def algo_trading_allowed(self) -> bool | None:
        try:
            ti = self.mt5.terminal_info()
            return None if ti is None else bool(getattr(ti, "trade_allowed", True))
        except Exception:
            return None

    def terminal_alive(self) -> bool:
        """Terminal reageert (IPC werkt) maar is mogelijk niet met de server verbonden.
        In dat geval herstelt MT5 de serververbinding zelf; opnieuw inloggen is dan schadelijk
        (veroorzaakt 'Authorization failed' tijdens serveronderhoud)."""
        try:
            return self.mt5.terminal_info() is not None
        except Exception:
            return False

    @property
    def clock_verified(self) -> bool:
        """Geverifieerd = gemeten offset stabiel ÉN gelijk aan de gedocumenteerde brokerregel."""
        if not self.clock.verified:
            return False
        if self.time_rule == "NY_CLOSE_PLUS_7" and self.clock.offset_seconds != ny_close_offset(utc_now()):
            log.error("Gemeten offset %s wijkt af van brokerregel %s — geen handel",
                      self.clock.offset_seconds, ny_close_offset(utc_now()))
            return False
        return True

    def _hist_to_utc(self, server_epoch: float):
        if self.time_rule == "NY_CLOSE_PLUS_7":
            return server_epoch_to_utc_ny_close(server_epoch)
        return self.clock.server_to_utc(server_epoch)

    def mt5_paths(self) -> tuple[str, str, int] | None:
        """(gedeelde map Common, datamap van deze terminal, login) — voor de AI-aantekeningen in MT5."""
        try:
            ti, ai = self.mt5.terminal_info(), self.mt5.account_info()
            if ti is None or ai is None or not ti.commondata_path:
                return None
            return ti.commondata_path, ti.data_path, ai.login
        except Exception:
            return None

    @property
    def server_offset(self) -> int | None:
        return self.clock.offset_seconds

    # ---------- informatie ----------
    def account(self) -> AccountInfo | None:
        a = self.mt5.account_info()
        if a is None:
            return None
        return AccountInfo(a.login, a.server, a.currency, a.balance, a.equity, a.margin_free,
                           a.trade_mode == self.mt5.ACCOUNT_TRADE_MODE_DEMO)

    def symbol_spec(self) -> SymbolSpec | None:
        i = self.mt5.symbol_info(self.symbol)
        if i is None:
            return None
        return SymbolSpec(i.name, i.digits, i.point, i.trade_tick_size, i.trade_tick_value,
                          i.trade_contract_size, i.volume_min, i.volume_max, i.volume_step,
                          i.trade_stops_level, i.filling_mode)

    def tick(self) -> Tick | None:
        t = self.mt5.symbol_info_tick(self.symbol)
        recv = time.time()
        if t is None:
            return None
        src = t.time_msc / 1000.0
        self.clock.observe(src, recv)
        t_utc = self.clock.server_to_utc(src) if self.clock.verified else None
        return Tick(t_utc, t.bid, t.ask, int(t.time_msc), from_unix(recv))

    def ticks_since(self, src_msc: int) -> list[tuple] | None:
        """ALLE ticks (bid/ask-wijzigingen) na brontijd src_msc, met MT5-tijdstempel in ms → (utc_ms, bid, ask, src_msc).
        None = niet bruikbaar (klok ongeverifieerd of MT5 gaf niets terug dat aansluit); de engine valt dan terug op tick()."""
        if not self.clock.verified:
            return None
        cur = self.mt5.symbol_info_tick(self.symbol)
        if cur is None:
            return None
        now_src = int(cur.time_msc)
        # na een (her)start 4 u 15 min terug: de oefenarena en de 4-uurstrend hebben die geschiedenis nodig
        start = src_msc if src_msc and now_src - src_msc < 3_600_000 else now_src - 255 * 60_000
        arr = self.mt5.copy_ticks_from(self.symbol, int(start / 1000) - 1, 400000, self.mt5.COPY_TICKS_INFO)
        if arr is None or len(arr) == 0 or int(arr[-1]["time_msc"]) < now_src - 10_000:
            return None                       # sluit niet aan op de actuele koers: niet vertrouwen
        off_ms = self.clock.server_to_utc(0).timestamp() * 1000      # server-epoch → UTC
        return [(int(r["time_msc"]) + off_ms, float(r["bid"]), float(r["ask"]), int(r["time_msc"]))
                for r in arr if int(r["time_msc"]) > src_msc]

    def candles(self, timeframe: str, count: int) -> list[Candle]:
        rates = self.mt5.copy_rates_from_pos(self.symbol, self._tf[timeframe], 0, count)
        if rates is None:
            return []
        return [Candle(self.clock.server_to_utc(float(r["time"])), float(r["open"]),
                       float(r["high"]), float(r["low"]), float(r["close"]),
                       int(r["tick_volume"])) for r in rates]

    def candles_range(self, timeframe: str, start_utc, end_utc) -> list[Candle]:
        """Historische candles tussen twee UTC-tijden. MT5 interpreteert de grenzen als
        servertijd; we schuiven ze daarom met het GEMETEN offset (geen aanname)."""
        if self.time_rule == "NY_CLOSE_PLUS_7":
            # historie: gedocumenteerde brokerregel (live gecontroleerd tegen meting), ook als markt dicht is
            a = from_unix(start_utc.timestamp() + ny_close_offset(start_utc))
            b = from_unix(end_utc.timestamp() + ny_close_offset(end_utc))
        else:
            off = self.clock.offset_seconds
            if off is None or not self.clock_verified:
                from core.timeutil import ClockNotVerified
                raise ClockNotVerified("Serverklok-offset nog niet geverifieerd")
            a = from_unix(start_utc.timestamp() + off)
            b = from_unix(end_utc.timestamp() + off)
        rates = self.mt5.copy_rates_range(self.symbol, self._tf[timeframe], a, b)
        if rates is None:
            return []
        return [Candle(self._hist_to_utc(float(r["time"])), float(r["open"]),
                       float(r["high"]), float(r["low"]), float(r["close"]),
                       int(r["tick_volume"])) for r in rates]

    def positions(self, magic: int) -> list[Position]:
        ps = self.mt5.positions_get(symbol=self.symbol) or ()
        out = []
        for p in ps:
            if p.magic != magic:
                continue  # handmatige of andere trades worden NOOIT aangeraakt
            out.append(Position(p.ticket, BUY if p.type == self.mt5.POSITION_TYPE_BUY else SELL,
                                p.volume, p.price_open, p.sl, p.tp, p.magic, p.comment, p.profit,
                                self.clock.server_to_utc(p.time_msc / 1000) if self.clock.verified else None,
                                float(getattr(p, "swap", 0.0) or 0.0)))
        return out

    def eurusd(self) -> float | None:
        """Actuele EURUSD-koers (voor regels die in euro's zijn afgesproken). None als de broker hem niet geeft."""
        try:
            self.mt5.symbol_select("EURUSD", True)
            t = self.mt5.symbol_info_tick("EURUSD")
            if t and t.bid > 0 and t.ask > 0:
                return (t.bid + t.ask) / 2
        except Exception:
            pass
        return None

    def manual_positions(self, bot_magic: int) -> list[Position]:
        """Alleen LEZEN: posities op dit symbool die NIET van de bot zijn (handmatig). Worden nooit aangeraakt."""
        ps = self.mt5.positions_get(symbol=self.symbol) or ()
        return [Position(p.ticket, BUY if p.type == self.mt5.POSITION_TYPE_BUY else SELL, p.volume, p.price_open,
                         p.sl, p.tp, p.magic, p.comment, p.profit,
                         self.clock.server_to_utc(p.time_msc / 1000) if self.clock.verified else None)
                for p in ps if p.magic != bot_magic]

    # ---------- orders ----------
    def _rc(self, name: str) -> int:
        """Retcode/constante uit de package; vaste MQL5-waarde als terugval (tests met nep-module)."""
        return getattr(self.mt5, name, RETCODES.get(name, -1))

    def _category(self, retcode) -> str:
        """Brokerantwoord → categorie. Requote/prijs gewijzigd/geen prijs zijn NIET gevuld en worden NIET automatisch
        opnieuw geprobeerd (nieuwe koers = nieuw besluit). Time-out/verbinding = status onbekend."""
        for cat, names in RETCODE_CATEGORIES.items():
            if retcode in {self._rc(n) for n in names}:
                return cat
        return "OVERIG"

    def _filling_candidates(self) -> list[int]:
        """Vulwijzen voor een MARKTORDER in volgorde van voorkeur.

        MQL5-documentatie (ENUM_ORDER_TYPE_FILLING): bij Market Execution zijn FOK/IOC alleen toegestaan als de
        symboolvlaggen (filling_mode bit 1 = FOK, bit 2 = IOC) dat zeggen en is RETURN NOOIT toegestaan; bij Request/
        Instant zijn FOK en IOC altijd beschikbaar (RETURN ook); bij Exchange FOK/IOC volgens vlaggen, RETURN altijd.
        Voorkeur FOK (hele volume of niets → geen onbedoelde deelvulling), dan IOC. De oude terugval naar RETURN als
        er geen vlag stond zou bij Market Execution altijd 'ongeldige vulwijze' (10030) opleveren; daar proberen we
        nu IOC en dan FOK (de broker meldt geen vlag, maar één van beide moet hij accepteren)."""
        m = self.mt5
        info = m.symbol_info(self.symbol)
        fm = int(getattr(info, "filling_mode", 0) or 0)
        ex = getattr(info, "trade_exemode", None)
        fok, ioc, ret = m.ORDER_FILLING_FOK, m.ORDER_FILLING_IOC, m.ORDER_FILLING_RETURN
        flagged = ([fok] if fm & 1 else []) + ([ioc] if fm & 2 else [])
        if ex == self._rc("SYMBOL_TRADE_EXECUTION_MARKET"):
            return flagged or [ioc, fok]
        if ex == self._rc("SYMBOL_TRADE_EXECUTION_EXCHANGE"):
            return flagged + [ret]
        if ex in (self._rc("SYMBOL_TRADE_EXECUTION_REQUEST"), self._rc("SYMBOL_TRADE_EXECUTION_INSTANT")):
            return flagged + [x for x in (fok, ioc) if x not in flagged] + [ret]
        return (flagged or [fok, ioc]) + [ret]              # onbekende uitvoeringsmodus: voorzichtig, RETURN als laatste

    def _filling(self) -> int:
        if self._fill_ok is not None:
            return self._fill_ok
        return self._filling_candidates()[0]

    def _request(self, side: str, volume: float, magic: int, comment: str, filling: int | None = None,
                 **extra) -> dict:
        t = self.mt5.symbol_info_tick(self.symbol)
        return dict(action=self.mt5.TRADE_ACTION_DEAL, symbol=self.symbol, volume=volume,
                    type=self.mt5.ORDER_TYPE_BUY if side == BUY else self.mt5.ORDER_TYPE_SELL,
                    price=t.ask if side == BUY else t.bid, deviation=self.deviation,
                    magic=magic, comment=comment[:31], type_time=self.mt5.ORDER_TIME_GTC,
                    type_filling=self._filling() if filling is None else filling, **extra)

    def _send(self, side: str, volume: float, magic: int, comment: str, **extra):
        """order_send met vulwijze-terugval: alleen bij 'ongeldige vulwijze' (10030, order NIET uitgevoerd) wordt de
        volgende toegestane vulwijze geprobeerd. Geeft (request, result) terug; result None = geen antwoord."""
        cands = [self._fill_ok] if self._fill_ok is not None else self._filling_candidates()
        req, r = None, None
        for i, fill in enumerate(cands):
            req = self._request(side, volume, magic, comment, filling=fill, **extra)
            r = self.mt5.order_send(req)
            if r is None or r.retcode != self._rc("TRADE_RETCODE_INVALID_FILL") or i == len(cands) - 1:
                break
            log.warning("Vulwijze %s geweigerd (10030); volgende vulwijze proberen", fill)
        if r is not None and r.retcode in (self._rc("TRADE_RETCODE_DONE"), self._rc("TRADE_RETCODE_DONE_PARTIAL")):
            self._fill_ok = req["type_filling"]                # werkende vulwijze onthouden
        return req, r

    def _deal_info(self, deal_ticket) -> tuple[int | None, float | None]:
        """(positie-id, prijs) van de uitgevoerde deal; (None, None) als onbekend."""
        if not deal_ticket:
            return None, None
        try:
            ds = self.mt5.history_deals_get(ticket=deal_ticket) or ()
        except Exception:
            ds = ()
        if not ds:
            return None, None
        d = ds[0]
        return (getattr(d, "position_id", None) or None), (getattr(d, "price", None) or None)

    def margin_per_lot(self, side: str) -> float | None:
        t = self.mt5.symbol_info_tick(self.symbol)
        if not t:
            return None
        typ = self.mt5.ORDER_TYPE_BUY if side == BUY else self.mt5.ORDER_TYPE_SELL
        m = self.mt5.order_calc_margin(typ, self.symbol, 1.0, t.ask if side == BUY else t.bid)
        return float(m) if m and m > 0 else None

    def check_margin(self, side: str, volume: float) -> tuple[bool, str]:
        r = self.mt5.order_check(self._request(side, volume, 0, "check"))
        if r is None:
            return False, f"order_check mislukt: {self.mt5.last_error()}"
        acc = self.mt5.account_info()
        if r.margin <= 0 or acc is None or acc.margin_free < r.margin:
            return False, f"Onvoldoende marge (nodig {r.margin}, vrij {acc.margin_free if acc else '?'})"
        return True, f"marge {r.margin}"

    def market_order(self, side, volume, sl, tp, magic, comment) -> OrderResult:
        req, r = self._send(side, volume, magic, comment, sl=sl, tp=tp)
        req_price = req.get("price") if req else None
        if r is None:
            return OrderResult(False, "UNKNOWN", message=str(self.mt5.last_error()), req_price=req_price,
                               category="GEEN_ANTWOORD")
        cat = self._category(r.retcode)
        if cat in ("DONE", "PARTIAL"):
            pos_id, deal_price = self._deal_info(getattr(r, "deal", None))
            price = r.price or deal_price
            vol = r.volume or 0.0
            partial = cat == "PARTIAL" or (vol and vol + 1e-9 < volume)
            rem = round(volume - vol, 8) if partial else 0.0
            if partial:
                log.warning("Order %s GEDEELTELIJK gevuld: %s van %s lot (rest %s vervalt)", comment, vol, volume, rem)
            return OrderResult(True, "FILLED", r.order, price, vol, r.retcode, r.comment, req_price=req_price,
                               position=pos_id or r.order, category="PARTIAL" if partial else "DONE",
                               partial=bool(partial), remaining=rem)
        if cat in ("PLACED", "ONBEKEND"):
            # Geplaatst maar (nog) niet uitgevoerd, of time-out/verbinding: status onbekend → engine blokkeert en verifieert
            return OrderResult(False, "UNKNOWN", r.order or None, retcode=r.retcode, message=r.comment,
                               req_price=req_price, category=cat)
        if cat in ("REQUOTE", "PRICE_CHANGED", "PRICE_OFF"):
            log.warning("Order %s niet gevuld: %s (%s) — geen automatische herhaling", comment, cat, r.retcode)
        return OrderResult(False, "REJECTED", retcode=r.retcode, message=r.comment, req_price=req_price, category=cat)

    def close_position(self, pos: Position, comment: str) -> OrderResult:
        """Sluit een botpositie. Bij gedeeltelijke sluiting (DONE_PARTIAL) wordt het restvolume gemeld en ÉÉN keer
        opnieuw geprobeerd. Lukt dat niet: ok=False, status PARTIAL, remaining = nog open volume."""
        side = SELL if pos.side == BUY else BUY
        req, r = self._send(side, pos.volume, pos.magic, comment, position=pos.ticket)
        req_price = req.get("price") if req else None
        if r is None:
            return OrderResult(False, "UNKNOWN", pos.ticket, message=str(self.mt5.last_error()), req_price=req_price,
                               category="GEEN_ANTWOORD")
        cat = self._category(r.retcode)
        if cat not in ("DONE", "PARTIAL"):
            return OrderResult(False, "REJECTED", pos.ticket, r.price, r.volume, r.retcode, r.comment,
                               req_price=req_price, category=cat)
        if cat == "DONE" and not r.volume:
            closed = float(pos.volume)          # DONE zonder volume in het antwoord: volledig gesloten (geen 2e order)
        else:
            closed = float(r.volume or 0.0)
        rem = self._round_vol(pos.volume - closed)
        if rem > 0:
            log.warning("Positie %s gedeeltelijk gesloten: %s van %s lot; restant %s — één nieuwe poging",
                        pos.ticket, closed, pos.volume, rem)
            _, r2 = self._send(side, rem, pos.magic, comment, position=pos.ticket)
            if r2 is not None and self._category(r2.retcode) in ("DONE", "PARTIAL"):
                closed += float(r2.volume or 0.0)
                rem = self._round_vol(pos.volume - closed)
            msg = (r2.comment if r2 is not None else str(self.mt5.last_error()))
            if rem > 0:
                log.error("Positie %s NIET volledig gesloten: restant %s lot open", pos.ticket, rem)
                return OrderResult(False, "PARTIAL", pos.ticket, r.price, closed,
                                   r2.retcode if r2 is not None else r.retcode,
                                   f"restant {rem} lot nog open na herhaling ({msg})", req_price=req_price,
                                   category="PARTIAL", partial=True, remaining=rem)
            return OrderResult(True, "FILLED", pos.ticket, r.price, closed, r2.retcode, "gesloten in 2 delen",
                               req_price=req_price, category="PARTIAL", partial=True, remaining=0.0)
        return OrderResult(True, "FILLED", pos.ticket, r.price, closed, r.retcode, r.comment, req_price=req_price,
                           category="DONE", remaining=0.0)

    def _round_vol(self, v: float) -> float:
        try:
            step = float(self.mt5.symbol_info(self.symbol).volume_step) or 0.01
        except Exception:
            step = 0.01
        return max(0.0, round(round(v / step) * step, 8))

    def order_lookup(self, client_id: str, order_ticket: int | None = None) -> dict | None:
        """Zoek een verstuurde order terug ZONDER alleen op de comment te vertrouwen (brokers kunnen comments
        inkorten of overschrijven): eerst actieve orders, dan de orderhistorie op orderticket, dan op comment.
        Geeft {state, position, volume, price} of None (niets gevonden)."""
        m = self.mt5
        try:
            if order_ticket:
                if m.orders_get(ticket=order_ticket):
                    return {"state": "PENDING", "position": None, "volume": 0.0, "price": None}
                hist = m.history_orders_get(ticket=order_ticket) or ()
            else:
                hist = ()
            if not hist:
                now = time.time()                      # ruim venster: dekt elk server-offset (±2 dagen)
                allh = m.history_orders_get(from_unix(now - 2 * 86400), from_unix(now + 2 * 86400)) or ()
                hist = [o for o in allh if (o.comment or "") == client_id[:31]]
        except Exception:
            log.exception("history_orders_get mislukt")
            return None
        if not hist:
            return None
        o = hist[-1]
        states = {self._rc("ORDER_STATE_FILLED"): "FILLED", self._rc("ORDER_STATE_PARTIAL"): "PARTIAL",
                  self._rc("ORDER_STATE_CANCELED"): "CANCELED", self._rc("ORDER_STATE_REJECTED"): "REJECTED",
                  self._rc("ORDER_STATE_EXPIRED"): "EXPIRED"}
        state = states.get(o.state, "PENDING")
        vol = float(getattr(o, "volume_initial", 0) or 0) - float(getattr(o, "volume_current", 0) or 0)
        price = None
        pos_id = getattr(o, "position_id", None) or None
        if pos_id and state in ("FILLED", "PARTIAL"):
            try:
                ins = [d for d in (m.history_deals_get(position=pos_id) or ())
                       if d.entry == self._rc("DEAL_ENTRY_IN")]
                price = ins[0].price if ins else None
            except Exception:
                price = None
        return {"state": state, "position": pos_id, "volume": vol, "price": price}

    def modify_sl(self, pos: Position, sl: float) -> OrderResult:
        """Alleen de stop-loss van een BESTAANDE botpositie verplaatsen (TP blijft gelijk)."""
        req = {"action": self.mt5.TRADE_ACTION_SLTP, "symbol": self.symbol, "position": pos.ticket,
               "sl": float(sl), "tp": float(pos.tp or 0.0), "magic": pos.magic}
        r = self.mt5.order_send(req)
        if r is None:
            return OrderResult(False, "UNKNOWN", message=str(self.mt5.last_error()))
        ok = r.retcode == self.mt5.TRADE_RETCODE_DONE
        return OrderResult(ok, "MODIFIED" if ok else "REJECTED", pos.ticket, retcode=r.retcode, message=r.comment)

    def closed_position_tickets(self, magic: int, since_utc) -> list[int] | None:
        """Gesloten BOTposities sinds since_utc via history_deals_get. MT5 leest de grenzen als servertijd; we nemen
        een ruime marge (± 1 dag, geen aangenomen offset) en filteren daarna op magic + uitstapdeal."""
        a = from_unix(since_utc.timestamp() - 86400)
        b = from_unix(time.time() + 86400)
        deals = self.mt5.history_deals_get(a, b)
        if deals is None:
            log.warning("history_deals_get gaf niets terug: %s", self.mt5.last_error())
            return None
        bot = {d.position_id for d in deals if d.magic == magic and d.entry == self.mt5.DEAL_ENTRY_IN}
        out = {d.position_id for d in deals if d.entry == self.mt5.DEAL_ENTRY_OUT}
        bot |= {d.position_id for d in deals if d.magic == magic and d.entry == self.mt5.DEAL_ENTRY_OUT}
        return sorted(t for t in bot & out if t)

    def closed_trade(self, ticket: int) -> ClosedTrade | None:
        deals = self.mt5.history_deals_get(position=ticket)
        if not deals:
            return None
        ins = [d for d in deals if d.entry == self.mt5.DEAL_ENTRY_IN]
        outs = [d for d in deals if d.entry == self.mt5.DEAL_ENTRY_OUT]
        if not ins or not outs:
            return None
        reasons = {self.mt5.DEAL_REASON_SL: "SL", self.mt5.DEAL_REASON_TP: "TP",
                   self.mt5.DEAL_REASON_EXPERT: "BOT"}
        for k in ("DEAL_REASON_CLIENT", "DEAL_REASON_MOBILE", "DEAL_REASON_WEB"):
            if hasattr(self.mt5, k):
                reasons[getattr(self.mt5, k)] = "HANDMATIG"
        last = outs[-1]
        close_utc = (self.clock.server_to_utc(last.time_msc / 1000) if self.clock.verified
                     else from_unix(time.time()))
        return ClosedTrade(ticket, BUY if ins[0].type == self.mt5.DEAL_TYPE_BUY else SELL,
                           ins[0].volume, ins[0].price, last.price,
                           sum(d.profit for d in deals), sum(d.commission for d in deals),
                           sum(d.swap for d in deals), close_utc,
                           reasons.get(last.reason, "ONBEKEND"))
