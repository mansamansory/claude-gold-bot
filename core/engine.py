"""De trading-engine: één hoofdlus, één verantwoordelijke voor alle MT5-communicatie.

Volgorde van prioriteit: veiligheid > risicobeheer > strategie.
Bij twijfel over de werkelijke systeemstatus worden GEEN nieuwe posities geopend.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from datetime import timedelta

from core import market
from core.metrics import format_summary, summarize
from core.models import BUY, CLOSE, HOLD, SELL, Signal, signed_slippage
from core.holidays import special_day
from core.timeutil import NY_TZ, fmt_nl, iso, parse_iso, to_nl, utc_now
from mt5.base import TIMEFRAMES
from risk.risk_manager import RiskContext, RiskManager
from telegram import messages as M

log = logging.getLogger("cgb.engine")
MODE_RANK = {"READ_ONLY": 0, "SIGNAL_ONLY": 1, "AUTO_DEMO": 2}
LEGS = ("G1", "W3", "R", "AI", "AIB", "DAG", "AIDAG", "TL")   # poten die in het ordercommentaar CGB-<poot>-… herkend worden


def closed_only(candles, tf: str, now):
    """Alleen afgeronde candles: open + duur <= nu."""
    d = timedelta(seconds=TIMEFRAMES[tf])
    return [c for c in candles if c.open_utc + d <= now]


class Engine:
    def __init__(self, cfg, broker, db, tg, strategy, risk: RiskManager):
        self.cfg, self.broker, self.db, self.tg = cfg, broker, db, tg
        self.strategy, self.risk = strategy, risk
        self.symbol = cfg["broker"]["symbol"]
        self.magic = cfg["broker"]["magic_number"]
        self.prefix = cfg["broker"]["order_comment_prefix"]
        self.config_mode = cfg["mode"]
        self.paused = db.get("paused", False)
        self.safety_stop = db.get("safety_stop", False)
        self.known_tickets: set[int] = set()
        self.last_eval_candle = None
        self.status = None
        self.alert_delay = cfg.get("alerts", {}).get("short_glitch_seconds", 30)
        self._problem = None          # (status, sinds) van een lopend dataprobleem
        self._problem_alerted = False
        self.stop_confirm_until = None
        self.running = True
        self.is_demo = False
        self.spec = None
        self.reconnect_failures = 0
        self.next_reconnect = 0.0
        self.last_heartbeat = 0.0
        self.news = None            # NewsService (optioneel)
        self.waiting_terminal = False   # serververbinding weg, terminal leeft: wachten i.p.v. opnieuw inloggen
        self.disconnected_since = 0.0
        self.s1 = None              # S1-observatie (alleen meten/melden, nooit orders)
        self.btc = None             # BTC-EUR alleen-lezen adviesmodel (main.py koppelt feed + advisor)
        if cfg.get("s1_observer", {}).get("enabled"):
            from strategy.s1_observer import S1Observer
            self.s1 = S1Observer(db, tg, self.symbol)
        self.g1 = None              # G1 weekend-observatie (alleen meten/melden, nooit orders)
        if cfg.get("weekend_observer", {}).get("enabled"):
            from strategy.weekend_observer import WeekendObserver
            self.g1 = WeekendObserver(db, tg, self.symbol)
        self.wt = None              # WT weektrend: papieren meting (akkoord eigenaar 23-12-2026; nooit orders)
        if cfg.get("weektrend_observer", {}).get("enabled"):
            from strategy.weektrend import WeekTrendObserver
            self.wt = WeekTrendObserver(db, tg, self.symbol)
        self.k4 = None              # kantoor 4: papieren oefenkantoor (main.py koppelt; plaatst nooit orders)
        self.learner = None         # G1/W3-leerlus: schaduwvarianten + automatische rem + voorstellen (nooit orders)
        self.rlearner = None        # regime-bewaking H1/D1 + R-leerlus (alleen bij G1W3_PLUS_R_V1)
        if getattr(self.strategy, "name", "") in ("WEEKEND_G1_W3_V1", "G1W3_PLUS_R_V1"):
            from strategy.g1w3_learning import G1W3Learner
            self.learner = G1W3Learner(db, tg)
            if hasattr(self.strategy, "evaluate_all"):
                from strategy.regime_learning import Learners, RegimeLearner
                self.rlearner = RegimeLearner(db, tg, self.strategy.r)
                self.learner = Learners(self.learner, self.rlearner)
            self.strategy.brake = self.learner.braked
        self.macro = None           # nieuws-verrassingen meten (alleen meten, nooit orders; eigenaar 15-12-2026)
        if cfg.get("macro_verrassingen", {}).get("enabled"):
            from news.macro_surprise import MacroLogger
            self.macro = MacroLogger(db, cfg.get("macro_verrassingen"))
        self.kanalen = None         # signaalkanalen meten (alleen meten, nooit orders; eigenaar 15-12-2026)
        if cfg.get("kanaal_signalen", {}).get("enabled"):
            from news.kanaal_signalen import KanaalVolger
            self.kanalen = KanaalVolger(db, cfg.get("kanaal_signalen"))
        from core.livefeed import LiveFeed
        self.live = LiveFeed()          # eigenaar 15-12 20:37: elke tick (ms) → lopende candles + actuele trend
        self._live_prev, self._live_saved, self._live_fallback_logged = None, 0.0, False
        self.arena = None
        if cfg.get("oefenarena", {}).get("enabled", False):
            from strategy.oefenarena import Arena
            self.arena = Arena(db, tg, cfg["oefenarena"], strategy_cfg=cfg.get("strategy"),
                               dag_cfg=cfg.get("daghandel"))   # eigenaar 15-12 20:46: 24/7 oefenen op de live koers (papier); 20:50: ook S1/G1/W3/R-families
        self.ai = None
        if hasattr(self.strategy, "evaluate_all") and cfg.get("ai_trader", {}).get("enabled") is not None:
            from strategy.ai_trader import AITrader
            self.ai = AITrader(cfg.get("ai_trader", {}), db, tg, cfg.get("secrets", {}).get("ANTHROPIC_API_KEY"))
            self.strategy.ai = self.ai
        self.ai_b = None            # variant B naast A, beide op demo (eigenaar 17-12-2026 'laat versie 1 en 2 langs elkaar oefenen')
        if self.ai is not None and cfg.get("ai_trader_b", {}).get("enabled"):
            from strategy.ai_trader import AITrader
            self.ai_b = AITrader({**cfg.get("ai_trader", {}), "extra_regels": [], **cfg["ai_trader_b"]}, db, tg,
                                 cfg.get("secrets", {}).get("ANTHROPIC_API_KEY"), leg="AIB", learner=self.ai.learner)
            self.strategy.ai_b = self.ai_b
        self.dag = None             # poot DAG: daghandel (opdracht eigenaar 16-12-2026, ONBEWEZEN)
        if hasattr(self.strategy, "evaluate_all") and cfg.get("daghandel", {}).get("enabled"):
            from strategy.daghandel import DagLeg
            self.dag = DagLeg(cfg["daghandel"], db, tg)
            self.strategy.dag = self.dag
        self.aidag = None           # poot AIDAG: eigen AI-daghandelpositie (besluit eigenaar 16-12-2026 16:22, ONBEWEZEN)
        if self.ai is not None and cfg.get("ai_daghandel", {}).get("enabled"):
            from strategy.ai_daghandel import AIDagLeg
            self.aidag = AIDagLeg(cfg["ai_daghandel"], db, tg, self.ai)
            self.strategy.aidag = self.aidag
        self.tl = None              # poot TL: trendlijn-koop v2 (methode eigenaar, ronde 32; opdracht 19-12-2026, ONBEWEZEN)
        if hasattr(self.strategy, "evaluate_all") and cfg.get("trendlijn", {}).get("enabled"):
            from strategy.trendlijn import TrendlijnLeg
            self.tl = TrendlijnLeg(cfg["trendlijn"], db)
            self.strategy.tl = self.tl
        self._acc_ccy = None        # accountvaluta (voor de €-regels van DAG/AIDAG)
        self.lock = None
        if cfg.get("winststop", {}).get("enabled", False):
            from strategy.winststop import ProfitLock
            self.lock = ProfitLock(db, cfg["winststop"])
        self._deal_wacht: dict = {}   # ticket → uiterste tijd: gesloten, maar deal-info nog niet bij de broker zichtbaar
        self._svs_open: dict = {}     # ticket → uiterste tijd: winstposities die na een verlies-stop nog dicht moeten
        self._svs_oorzaak: list = []  # verlies-stops uit deze ronde
        self.guard = None
        if self.ai is not None and cfg.get("winstbescherming", {}).get("enabled", False):
            from strategy.winstbescherming import ProfitGuard
            self.guard = ProfitGuard(db, cfg["winstbescherming"])
        from strategy.manual_learning import ManualTracker
        self.manual = ManualTracker(db, tg, cfg.get("manual", {}))   # handmatige trades: alleen lezen + leren
        from core.config import ROOT as _ROOT
        from core.telemetry import Telemetry
        self.telemetry = Telemetry(cfg, db, _ROOT)                # deelnemen aan de hoofd-engine (opt-in)
        self._tele_thread = None
        self._news_seen = None
        self.perf = {"n": 0, "sum": 0.0, "max": 0.0, "traag": 0}
        self._last_hold: dict = {}
        self.stop_file = getattr(self, "stop_file", None)
        self._alive_at = 0.0   # duur hoofdlus (ms) sinds start
        self._tf_cache: dict = {}    # H1/D1-candles: alleen opnieuw ophalen als er een nieuwe candle kan zijn

    # ------------------------------------------------------------------ modus
    @property
    def mode(self) -> str:
        override = self.db.get("mode_override")
        if override and MODE_RANK[override] < MODE_RANK[self.config_mode]:
            return override
        if self.config_mode == "AUTO_DEMO" and not self.is_demo:
            return "SIGNAL_ONLY"  # nooit automatisch handelen op een niet-demo-account
        return self.config_mode

    # ------------------------------------------------------------------ start
    def startup(self) -> bool:
        if not self.broker.connect():
            self.tg.send(M.alert("START MISLUKT", "Geen verbinding met MT5."))
            return False
        acc = self.broker.account()
        self.spec = self.broker.symbol_spec()
        if acc is None or self.spec is None:
            self.tg.send(M.alert("START MISLUKT", "Account- of symboolinformatie ontbreekt."))
            return False
        if not self._account_ok(acc, "start") and self.config_mode == "AUTO_DEMO":
            self.tg.send(M.alert("GEEN DEMO-ACCOUNT",
                                 "Account is geen demo (of niet MT5_LOGIN). Automatische handel geblokkeerd; "
                                 "modus SIGNAL_ONLY."))
        self._acc_ccy = acc.currency
        if self.db.get("initial_equity") is None:
            self.db.set("initial_equity", acc.equity)
        self.known_tickets = {p.ticket for p in self.broker.positions(self.magic)}
        self._check_unclean_restart()
        self._reconcile_closed()
        self.db.event("INFO", "START", f"mode={self.mode} login={acc.login} server={acc.server}")
        self.tg.send("\n".join([M.HEADER, "", "Bot GESTART", f"Modus: {self.mode}",
                                f"Account: {'DEMO' if acc.is_demo else 'LIVE'} {acc.login} @ {acc.server}",
                                f"Equity: {acc.equity:.2f} {acc.currency}",
                                f"Open botposities: {len(self.known_tickets)}",
                                f"Tijd: {fmt_nl(utc_now())}"]))
        self.tg.start_polling()
        if self.news:
            self.news.start()
        if self.btc is not None:
            self.btc.feed.start()
        return True

    def _check_unclean_restart(self) -> None:
        """Vorige run zonder STOP-afmelding beëindigd (crash, Windows-update, stroom)? Dan één melding."""
        try:
            row = self.db.conn.execute(
                "SELECT kind, ts_utc FROM events WHERE kind IN ('START','STOP') ORDER BY id DESC LIMIT 1").fetchone()
            if not row or row[0] != "START":
                return
            last = self.db.conn.execute("SELECT MAX(ts_utc) FROM events").fetchone()[0]
            when = fmt_nl(parse_iso(last)) if last else "onbekend"
            self.db.event("WARNING", "ONVERWACHTE_HERSTART", f"vorige run zonder STOP; laatste activiteit {last}")
            self.tg.send(M.alert("ONVERWACHTE HERSTART",
                                 f"De vorige run stopte zonder afmelding (laatste activiteit {when}).\n"
                                 "Mogelijke oorzaak: Windows-update, stroomuitval of crash. Open posities blijven "
                                 "beschermd door broker-side SL/TP."))
        except Exception as e:
            log.exception("Herstartcontrole mislukt")
            self.db.event("WARNING", "HERSTARTCONTROLE_FOUT", repr(e))

    def shutdown(self, reason: str = "normaal") -> None:
        self.running = False
        self.db.event("INFO", "STOP", reason)
        self.tg.send(M.alert("BOT GESTOPT", f"Reden: {reason}\nBroker-side SL/TP blijven actief op open posities."))
        self.tg.stop()
        if self.news:
            self.news.stop()
        if self.btc is not None:
            self.btc.feed.stop()
        self.broker.shutdown()

    # ------------------------------------------------------------------ hoofdlus
    def run(self) -> None:
        poll = self.cfg["loop"]["poll_seconds"]
        while self.running:
            try:
                t0 = time.perf_counter()
                self.step()
                self._perf_add((time.perf_counter() - t0) * 1000)
            except Exception as e:  # nooit stil crashen; geen nieuwe trades bij onbekende fout
                log.exception("Onverwachte fout in hoofdlus")
                self.db.event("ERROR", "EXCEPTION", repr(e))
                self._trip_safety(f"Onverwachte fout: {e!r}")
            time.sleep(poll)

    def _live_step(self, now, tick) -> None:
        """Alle ticks sinds de vorige ronde ophalen (ms), actuele trend bijwerken, opslaan voor het dashboard en de AI
        direct laten kijken bij een omslag van de korte-termijn-trend."""
        got = self.broker.ticks_since(self.live.last_src_msc) if hasattr(self.broker, "ticks_since") else None
        if got is None:
            if not self._live_fallback_logged and hasattr(self.broker, "ticks_since"):
                log.info("Live-feed: tickgeschiedenis niet bruikbaar, terugval op laatste koers per ronde")
                self._live_fallback_logged = True
            self.live.ingest_tick(tick)
        else:
            if self._live_fallback_logged or self.live.n_total == 0:
                log.info("Live-feed: tickstroom actief (%d ticks binnen)", len(got))
                self._live_fallback_logged = False
            self.live.ingest(got)
        if time.monotonic() - self._live_saved < 1.0:
            return
        self._live_saved = time.monotonic()
        m5 = self._candles_cached("M5", 300, now)
        cur = self.live.trend(m5)
        if not cur:
            return
        cur["lopend"] = {tf: self.live.forming(tf) for tf in ("M1", "M5", "M15", "H1")}
        if self.arena is not None:
            try:   # oefenen mag de bot nooit hinderen
                from core.livefeed import _atr_m5
                self.arena.step(now, self.live, _atr_m5(m5), self._arena_h1(now), d1=self._arena_d1(now))
            except Exception as e:
                log.exception("Oefenarena fout")
                self.db.event("WARNING", "ARENA_ERROR", repr(e))
        if self.cfg.get("mt5_notities", {}).get("enabled", True):
            try:   # AI-aantekeningen ook in MT5 (indicator leest dit bestand); mag de bot nooit hinderen
                if getattr(self, "_mt5_notes", None) is None:
                    from core.mt5_notities import Exporter
                    self._mt5_notes = Exporter(self.db, self.broker)
                self._mt5_notes.step(now)
            except Exception:
                log.warning("MT5-aantekeningen schrijven mislukt", exc_info=True)
        self.db.set("live_trend", cur)
        from core.livefeed import flip
        txt = flip(self._live_prev, cur)
        self._live_prev = cur
        if txt and self.ai is not None and hasattr(self.ai, "trend_trigger"):
            self.ai.trend_trigger(now, txt)

    stop_file = None  # pad naar data/STOP; aangemaakt door STOP_BOT.bat

    def step(self) -> None:
        now = utc_now()
        if self.stop_file and self.stop_file.exists():
            self.stop_file.unlink()
            self.running = False
            return
        self._process_commands()
        self._maybe_raise_problem()
        if self.stop_file and (self.stop_file.parent / "NOODSTOP").exists():
            try:
                self._noodstop(self.stop_file.parent)
            except Exception as e:
                log.exception("Noodstop mislukt")
                self.db.event("ERROR", "NOODSTOP", repr(e))
        if self.stop_file and (self.stop_file.parent / "VEILIGHEID_RESET").exists():
            try:
                self._veiligheid_reset(self.stop_file.parent)
            except Exception as e:
                log.exception("Veiligheidsreset mislukt")
                self.db.event("ERROR", "VEILIGHEID_RESET", repr(e))
        if self.stop_file and (self.stop_file.parent / "TESTKNOP").exists():
            (self.stop_file.parent / "TESTKNOP").unlink()
            self.tg.send(self.send_test_buttons())
        if getattr(self.tg, "outbox", None):
            self.tg.flush()
        self._heartbeat()
        self._touch_alive()
        self._telemetry_tick()
        self._news_tick(now)
        self._housekeeping(now)
        if self.btc is not None:
            try:  # BTC-meldingen staan los van MT5 en mogen de bot nooit hinderen
                self.btc.step(now)
            except Exception as e:
                log.exception("BTC-advies fout")
                self.db.event("WARNING", "BTC_ERROR", repr(e))

        if not self.broker.is_connected():
            self._handle_disconnect()
            return
        if self.reconnect_failures or self.waiting_terminal:
            secs = int(time.time() - self.disconnected_since) if self.disconnected_since else 0
            if self._problem_alerted:
                self.tg.send(M.alert("VERBINDING HERSTELD", f"MT5 is weer verbonden (na {secs} s)."))
            else:
                self.db.event("INFO", "KORTE_HAPERING", f"verbinding {secs} s weg, zonder melding hersteld")
            self.reconnect_failures = 0
            self._account_ok(self.broker.account(), "na herverbinden")
        self.waiting_terminal = False
        self.disconnected_since = 0.0

        tick = self.broker.tick()
        try:   # handmatige orders vanuit het dashboard (eigenaar 16-12 18:31); mag de bot nooit hinderen
            self._dash_orders(now, tick)
        except Exception as e:
            log.exception("Dashboard-order fout")
            self.db.event("WARNING", "DASH_ORDER_FOUT", repr(e))
        age = (now - tick.time_utc).total_seconds() if tick and tick.time_utc else None
        d = self.cfg["data"]
        offset = self.broker.server_offset
        if offset is not None:
            if self.db.get("server_offset") != offset:
                self.db.set("server_offset", offset)  # laatst gemeten waarde, alleen voor sessie-indeling
        else:
            offset = self.db.get("server_offset")
        status = market.classify(True, self.broker.clock_verified, age, d["max_tick_age_seconds"],
                                 now, d["sessions_server_time"], offset)
        if status == market.STALE:
            ny = now.astimezone(NY_TZ)
            hday = special_day(ny.date())
            if hday and ny.hour >= 12:
                status = market.CLOSED
                key = f"feestdag_{ny.date()}"
                if not self.db.get(key):
                    self.db.set(key, True)
                    self.db.event("INFO", "FEESTDAG_SLUITING", f"{hday}: geen ticks na 12:00 NY → GESLOTEN")
        self._set_status(status)
        if status == market.OPEN:
            try:   # live koersstroom mag de bot nooit hinderen
                self._live_step(now, tick)
            except Exception as e:
                log.exception("Live-feed fout")
                self.db.event("WARNING", "LIVE_ERROR", repr(e))
        if self.s1 is not None:
            try:  # observatie mag de bot nooit hinderen
                self.s1.step(now, self.broker, status == market.OPEN)
            except Exception as e:
                log.exception("S1-observatie fout")
                self.db.event("WARNING", "S1_OBS_ERROR", repr(e))
        if self.g1 is not None:
            try:  # observatie mag de bot nooit hinderen
                self.g1.step(now, self.broker, status == market.OPEN)
            except Exception as e:
                log.exception("G1-observatie fout")
                self.db.event("WARNING", "G1_OBS_ERROR", repr(e))
        if self.wt is not None:
            try:  # meting mag de bot nooit hinderen
                self.wt.step(now, self.broker, status == market.OPEN)
            except Exception as e:
                log.exception("Weektrend-meting fout")
                self.db.event("WARNING", "WT_OBS_ERROR", repr(e))
        if self.k4 is not None:
            try:  # papieren kantoor mag de bot nooit hinderen
                self.k4.step(now, self.broker, status == market.OPEN)
            except Exception as e:
                log.exception("Kantoor 4 fout")
                self.db.event("WARNING", "K4_ERROR", repr(e))
        if self.learner is not None:
            try:  # leerlus mag de bot nooit hinderen
                self.learner.step(now, self.broker, status == market.OPEN)
            except Exception as e:
                log.exception("Leerlus fout")
                self.db.event("WARNING", "LEREN_ERROR", repr(e))

        if self.macro is not None and self.news is not None:
            try:  # meten mag de bot nooit hinderen
                self.macro.step(now, self.broker, self.news.relevant_events())
            except Exception as e:
                log.exception("Macro-meting fout")
                self.db.event("WARNING", "MACRO_ERROR", repr(e))
        if self.kanalen is not None:
            try:  # meten mag de bot nooit hinderen
                self.kanalen.step(now, self.broker)
            except Exception as e:
                log.exception("Kanaal-meting fout")
                self.db.event("WARNING", "KANAAL_ERROR", repr(e))
        acc = self.broker.account()
        if acc is None:
            self._set_status(market.DISCONNECTED)
            return
        self._account_ok(acc, "lus")
        self._day_rollover(now, acc.equity)
        positions = self.broker.positions(self.magic)
        self._sync_positions(positions)
        try:   # regel eigenaar 23-12-2026 17:13: stop met verlies geraakt → alle botposities in de winst direct dicht
            if self._sluit_winst_na_stop(positions, status):
                positions = self.broker.positions(self.magic)
        except Exception as e:
            log.exception("Sluiten na verlies-stop mislukt")
            self.db.event("ERROR", "STOPVERLIES_FOUT", repr(e))
        try:   # GAP 4: elke botpositie moet een stop-loss houden
            self._guard_stops(positions, tick)
        except Exception as e:
            log.exception("SL-bewaking mislukt")
            self.db.event("ERROR", "SL_BEWAKING_FOUT", repr(e))
        self._resolve_pending(positions, now)
        try:  # handmatige trades vastleggen (alleen lezen) — mag de bot nooit hinderen
            extra = {"spread": round(tick.spread, 2) if tick else None,
                     "atr_h1": round(self.strategy.r.state.get("atr") or 0, 2) if hasattr(self.strategy, "r") else None}
            if self.news:
                extra["sentiment_6u"] = round(self.news.sentiment(now)[0], 2)
            self.manual.step(now, self.broker, self.magic, extra)
        except Exception as e:
            log.exception("Handmatig volgen fout")
            self.db.event("WARNING", "HANDMATIG_ERROR", repr(e))

        ctx = self._risk_ctx(acc, positions, tick, status, now)
        if self.risk.drawdown_breached(ctx) and not self.safety_stop:
            self._trip_safety(f"Maximale drawdown bereikt ({self.risk.drawdown_pct(ctx):.2f}%)")

        if self.ai is not None:
            try:   # leerlus: werkboek bijwerken in het weekend (markt dicht, GPU vrij)
                self.ai.learner.tick_any(now)
            except Exception:
                log.exception("AI-leerlus (weekend) mislukt")
        if status != market.OPEN:
            return
        probe = closed_only(self.broker.candles("M1", 3) or [], "M1", now)
        if not probe or probe[-1].open_utc == self.last_eval_candle:
            return  # alleen evalueren bij een NIEUWE afgeronde M1-candle (goedkope controle: 3 candles)
        m1 = closed_only(self.broker.candles("M1", 300), "M1", now)
        if not m1 or m1[-1].open_utc == self.last_eval_candle:
            return
        self.last_eval_candle = m1[-1].open_utc
        m5 = closed_only(self.broker.candles("M5", 300), "M5", now)
        m15 = closed_only(self.broker.candles("M15", 300), "M15", now)
        if hasattr(self.strategy, "evaluate_all"):
            h1 = self._candles_cached("H1", 1000, now)
            legs_now = self._legs(positions)
            self.strategy.ai_open = self._ai_positions(positions)
            self.strategy.ai_b_open = self._ai_positions(positions, "AIB")
            if self.dag is not None:
                self.strategy.d1 = self._candles_cached("D1", 400, now)
            if self.ai is not None and self.ai.should_ask(now):
                try:   # vraagt in een eigen draad; de beslissing komt de volgende minuut binnen
                    from strategy.ai_trader import build_snapshot
                    snap = build_snapshot(now, tick, h1, self._candles_cached("D1", 400, now), m15, legs_now, self.db,
                                          self.news, round(tick.spread, 2) if tick else None, m5,
                                          self._ai_positions(positions), live=self.live)
                    if self.aidag is not None:   # eigen AI-daghandelpositie: kan die vandaag nog?
                        snap["dagpositie"] = self.aidag.snapshot_info(now, legs_now.get("AIDAG"))
                    self.ai.ask_async(now, snap)
                except Exception as e:
                    log.exception("AI-marktbeeld mislukt")
                    self.db.event("WARNING", "AI_ERROR", repr(e))
            if self.ai_b is not None and not (self.ai is not None and self.ai._busy) and self.ai_b.should_ask(now):
                try:   # variant B: zelfde marktbeeld, eigen posities en eigen werkboek; nooit tegelijk met A (één model)
                    from strategy.ai_trader import build_snapshot
                    snap_b = build_snapshot(now, tick, h1, self._candles_cached("D1", 400, now), m15, legs_now, self.db,
                                            self.news, round(tick.spread, 2) if tick else None, m5,
                                            self._ai_positions(positions, "AIB"), live=self.live)
                    self.ai_b.ask_async(now, snap_b)
                except Exception as e:
                    log.exception("AI-B-marktbeeld mislukt")
                    self.db.event("WARNING", "AI_ERROR", f"B: {e!r}")
            if self.ai is not None:
                try:   # leerlus: schaduwscores, reflectie, automatisch terugdraaien — mag de bot nooit hinderen
                    self.ai.learner.tick_open(now, m15)
                except Exception:
                    log.exception("AI-leerlus mislukt")
            for dl in (self.dag, self.aidag):
                if dl is None or self.mode != "AUTO_DEMO" or not positions:
                    continue
                try:   # DAG/AIDAG-meeloopstop (regel eigenaar 16-12): < +€25 stop vast; vanaf +€25 volgt hij de beste koers
                    rate = self._eur_rate(acc)
                    for pos, sl, why in dl.trail_plan(positions, tick, rate, self.spec, self._orig_sl):
                        r = self.broker.modify_sl(pos, sl)
                        self.db.event("INFO" if r.ok else "WARNING", f"{dl.leg}_MEELOOP",
                                      f"ticket {pos.ticket} {pos.sl} → {sl} {r.status}: {why}")
                        if r.ok and not self.db.get(f"{dl.prefix}_gemeld_{pos.ticket}"):
                            self.db.set(f"{dl.prefix}_gemeld_{pos.ticket}", True)
                            self.tg.send(f"{M.HEADER}\n\n🔒 {dl.leg}: winst ≥ €{dl.trail_from:.0f} — stop loopt nu mee\n"
                                         f"{pos.side} {pos.volume} @ {pos.price_open:.2f} · stop → {sl:.2f}\n{why}")
                    positions = self.broker.positions(self.magic)
                    legs_now = self._legs(positions)
                except Exception as e:
                    log.exception("%s-meeloopstop mislukt", dl.leg)
                    self.db.event("WARNING", f"{dl.leg}_MEELOOP_FOUT", repr(e))
            if self.lock is not None and self.mode == "AUTO_DEMO" and positions:
                try:   # meebewegende winststop (regel eigenaar 15-12): ≥ €60 → stop op +€50, daarna 70% van de piek
                    eur = self.broker.eurusd() if hasattr(self.broker, "eurusd") else None
                    for pos, sl, why in self.lock.plan(positions, tick, eur, self.spec):
                        r = self.broker.modify_sl(pos, sl)
                        self.db.event("INFO" if r.ok else "WARNING", "WINSTSTOP",
                                      f"ticket {pos.ticket} {pos.sl} → {sl} {r.status}: {why}")
                        if r.ok and self._first_lock(pos.ticket):
                            self.tg.send(f"{M.HEADER}\n\n🔒 Winst vastgezet ({self._legs_name(pos)})\n"
                                         f"{pos.side} {pos.volume} @ {pos.price_open:.2f} · stop → {sl:.2f}\n{why}")
                    positions = self.broker.positions(self.magic)
                    legs_now = self._legs(positions)
                except Exception as e:
                    log.exception("Winststop mislukt")
                    self.db.event("WARNING", "WINSTSTOP_FOUT", repr(e))
            if self.guard is not None and self.mode == "AUTO_DEMO" and positions:
                try:   # winstbescherming AI-posities (regel eigenaar 15-12): ≥ €50 netto + aanwijzing + M1-bevestiging
                    eur = self.broker.eurusd() if hasattr(self.broker, "eurusd") else None
                    for pos, why in self.guard.check(positions, m1, m5, eur):
                        r = self.broker.close_position(pos, f"{self.prefix}-winst")
                        self.db.event("INFO" if r.ok else "WARNING", "WINSTBESCHERMING",
                                      f"ticket {pos.ticket} {r.status}: {why}")
                        if r.ok:
                            self.tg.send(f"{M.HEADER}\n\n💰 AI-positie gesloten door winstbescherming\n"
                                         f"{pos.side} {pos.volume} @ {pos.price_open:.2f}\nReden: {why}")
                        else:
                            self.tg.send(M.alert("WINSTBESCHERMING: SLUITEN MISLUKT", f"{r.status} {r.retcode} {r.message}"))
                    positions = self.broker.positions(self.magic)
                    legs_now = self._legs(positions)
                except Exception as e:
                    log.exception("Winstbescherming mislukt")
                    self.db.event("WARNING", "WINSTBESCHERMING_FOUT", repr(e))
            sigs = self.strategy.evaluate_all(m1, m5, m15, h1, legs_now)
            if self.rlearner is not None:
                try:  # bewaking/leerlus mag de bot nooit hinderen
                    d1 = self._candles_cached("D1", 400, now)
                    self.rlearner.step(now, m1, h1, d1)
                except Exception as e:
                    log.exception("Regime-leerlus fout")
                    self.db.event("WARNING", "REGIME_ERROR", repr(e))
            for sig in sigs:
                if sig.action != HOLD:   # na elke actie posities/risico opnieuw ophalen
                    acc = self.broker.account() or acc
                    positions = self.broker.positions(self.magic)
                    ctx = self._risk_ctx(acc, positions, self.broker.tick() or tick, status, now)
                self._handle_signal(sig, tick, acc, positions, ctx)
            return
        side = positions[0].side if positions else None
        sig = self.strategy.evaluate(m1, m5, m15, side)
        if positions and sig.action in (BUY, SELL):   # strategie met één poot: nooit bijstapelen
            self.db.signal(sig, self.mode, "GEBLOKKEERD: één positie per poot")
            return
        self._handle_signal(sig, tick, acc, positions, ctx)

    def _release(self, sig: Signal) -> None:
        """Instap tegengehouden VÓÓR verzending (spread, risico, nieuws, marge, open order): de strategie mag het
        binnen haar eigen instapvenster de volgende minuut opnieuw proberen. Nooit na een verzonden order."""
        fn = getattr(self.strategy, "release", None)
        if fn is not None and sig.action in (BUY, SELL):
            try:
                fn(sig)
            except Exception:
                log.exception("release mislukt")

    @staticmethod
    def _ai_positions(positions, leg: str = "AI") -> list:
        return [p for p in positions if (p.comment or "").startswith(f"CGB-{leg}-")]

    def _ai_of(self, leg):
        return self.ai_b if leg == "AIB" else self.ai

    def _legs(self, positions) -> dict:
        """Poot per open botpositie, uit het ordercommentaar CGB-<poot>-…; oude posities: BUY=G1, SELL=W3."""
        legs = {}
        for p in positions:
            parts = (p.comment or "").split("-")
            leg = parts[1] if len(parts) >= 3 and parts[1] in LEGS else ("G1" if p.side == BUY else "W3")
            legs.setdefault(leg, p)
        return legs

    # ------------------------------------------------------------------ status
    def _set_status(self, status: str) -> None:
        if status == self.status:
            return
        prev, self.status = self.status, status
        log.info("Marktstatus %s -> %s", prev, status)
        self.db.event("INFO", "STATUS", f"{prev}->{status}")
        bad = (market.STALE, market.DISCONNECTED)
        if prev is not None and status in bad:
            if self._problem is None:
                self._problem, self._problem_alerted = (status, time.time()), False
            else:
                self._problem = (status, self._problem[1])
            self._maybe_raise_problem()
        elif prev in bad:
            if status == market.OPEN and self._problem_alerted:
                self.tg.send(M.alert("DATA HERSTELD", "Actuele marktdata ontvangen."))
            elif self._problem:
                dur = time.time() - self._problem[1]
                self.db.event("INFO", "KORTE_HAPERING", f"{prev} {dur:.0f} s, zonder melding hersteld")
            self._problem, self._problem_alerted = None, False

    def _maybe_raise_problem(self) -> None:
        """Haperingen korter dan alert_delay (standaard 30 s) alleen loggen; daarna pas Telegram-melding."""
        if self._problem and not self._problem_alerted and time.time() - self._problem[1] >= self.alert_delay:
            self._problem_alerted = True
            self.tg.send(M.alert("DATAPROBLEEM", f"Status: {self.status}. Geen nieuwe trades."))

    def _touch_alive(self) -> None:
        """Elke 30 s data/alive bijwerken (geen databaseschrijfactie): de waakhond ziet een vastgelopen lus binnen 10 min."""
        if self.stop_file is None or time.time() - self._alive_at < 30:
            return
        self._alive_at = time.time()
        try:
            p = self.stop_file.parent / "alive"
            p.touch()
            os.utime(p, None)
        except OSError:
            pass

    def _telemetry_tick(self) -> None:
        """Versturen naar de hub in een eigen draad: de handelslus wacht nooit op het netwerk."""
        if os.environ.get("CGB_GEEN_DEELNAME") or not self.telemetry.enabled \
                or (self._tele_thread and self._tele_thread.is_alive()):
            return
        if time.time() < self.telemetry.next_send:
            return
        import sqlite3 as _sq
        import threading

        def run():
            try:
                from data.db import Database
                own = Database(db_path)
                try:
                    res = self.telemetry.step(db=own)
                finally:
                    own.conn.close()
                if res.startswith("update:"):
                    _, ver, notes = res.split(":", 2)
                    self.tg.send(f"{M.HEADER}\n\n🆕 Nieuwe versie {ver} beschikbaar bij de beheerder.\n{notes}\n"
                                 "Er verandert niets tot jij hem zelf installeert.")
            except (_sq.Error, OSError, ValueError) as e:
                log.info("Deelnemen: %s", e)
            except Exception:
                log.exception("Deelnemen fout")
        from pathlib import Path
        db_path = Path(self.db.conn.execute("PRAGMA database_list").fetchone()[2])
        self._tele_thread = threading.Thread(target=run, daemon=True)
        self._tele_thread.start()

    def publish(self, text: str) -> str:
        """Beheerder: biedt het nieuwste deelpakket (data/releases) aan deelnemers aan via de hub. '/publiceer intrekken'."""
        import json as _json
        from core.config import ROOT
        if not self.cfg.get("hub", {}).get("enabled"):
            return "Publiceren kan alleen op de pc van de beheerder (hub staat uit)."
        rel_dir, target = ROOT / "data" / "releases", ROOT / "data" / "hub_release.json"
        if "intrekken" in text:
            target.unlink(missing_ok=True)
            return "Update-aanbod ingetrokken. Deelnemers krijgen geen nieuwe meldingen."
        from tools.updater import vtuple
        rels = sorted(rel_dir.glob("release-*.json"), key=lambda p: vtuple(p.stem.split("-", 1)[1]))
        if not rels:
            return "Nog geen deelpakket gebouwd (vraag Claude om het pakket te bouwen)."
        rel = _json.loads(rels[-1].read_text(encoding="utf-8"))
        if not (rel_dir / rel["bestand"]).exists():
            return f"Pakketbestand {rel['bestand']} ontbreekt."
        parts = text.split(None, 1)
        if len(parts) > 1:
            rel["notities"] = parts[1][:300]
        target.write_text(_json.dumps(rel, ensure_ascii=False), encoding="utf-8")
        self.db.event("INFO", "PUBLICEER", f"versie {rel['versie']}")
        return (f"📦 Versie {rel['versie']} ({rel.get('grootte_mb')} MB) aangeboden aan deelnemers.\n"
                f"Notities: {rel['notities']}\nIntrekken: /publiceer intrekken")

    def _perf_add(self, ms: float) -> None:
        p = self.perf
        p["n"] += 1
        p["sum"] += ms
        p["max"] = max(p["max"], ms)
        if ms > 1000:
            p["traag"] += 1

    def perf_line(self) -> str:
        p = self.perf
        if not p["n"]:
            return "Hoofdlus: nog geen metingen"
        return (f"Hoofdlus: gem {p['sum'] / p['n']:.0f} ms, max {p['max']:.0f} ms, {p['traag']}× > 1 s "
                f"({p['n']} rondes)")

    def _arena_h1(self, now):
        """Afgeronde H1-candles voor de oefenarena (S1-stop, R-regime): de engine-cache, hooguit 1× per minuut ververst."""
        if time.monotonic() - getattr(self, "_arena_h1_at", -1e9) >= 60 or "H1" not in self._tf_cache:
            self._arena_h1_at = time.monotonic()
            try:
                return self._candles_cached("H1", 1000, now)
            except Exception:
                log.warning("Oefenarena: H1-candles niet beschikbaar", exc_info=True)
        c = self._tf_cache.get("H1")
        return c[1] if c else None

    def _arena_d1(self, now):
        """Afgeronde D1-candles (NY-dagen) voor de DAG-familie in de oefenarena; engine-cache (per uur ververst)."""
        try:
            return self._candles_cached("D1", 400, now)
        except Exception:
            log.warning("Oefenarena: D1-candles niet beschikbaar", exc_info=True)
            return None

    def _candles_cached(self, tf: str, count: int, now):
        """H1/D1 alleen opnieuw ophalen bij een nieuw uur (H1: ook de eerste 3 minuten, zodat de net
        gesloten candle zeker binnen is). Scheelt elke minuut ±1400 candles ophalen."""
        key = (now.date(), now.hour, now.minute < 3) if tf == "H1" else (now.date(), now.hour)
        c = self._tf_cache.get(tf)
        if c is None or c[0] != key or (tf == "H1" and key[2]):
            self._tf_cache[tf] = (key, closed_only(self.broker.candles(tf, count) or [], tf, now))
        return self._tf_cache[tf][1]

    def _heartbeat(self) -> None:
        if time.time() - self.last_heartbeat >= self.cfg["loop"]["heartbeat_minutes"] * 60:
            self.last_heartbeat = time.time()
            self.db.event("INFO", "HEARTBEAT", f"status={self.status} mode={self.mode} | {self.perf_line()}")
            log.info("Heartbeat: status=%s mode=%s | %s", self.status, self.mode, self.perf_line())

    TERMINAL_WAIT_S = 600   # zolang de terminal zelf leeft: 10 min wachten op eigen herstel van MT5

    def _handle_disconnect(self) -> None:
        self._set_status(market.DISCONNECTED)
        L = self.cfg["loop"]
        now_s = time.time()
        if not self.disconnected_since:
            self.disconnected_since = now_s
        if self.broker.terminal_alive() and now_s - self.disconnected_since < self.TERMINAL_WAIT_S:
            # Alleen de server is weg (bv. weekendonderhoud): MT5 herstelt dit zelf. Niet opnieuw inloggen.
            if not self.waiting_terminal:
                self.waiting_terminal = True
                log.warning("MT5-terminal leeft, serververbinding weg — wacht op automatisch herstel (max 10 min)")
                self.db.event("WARNING", "SERVER_DISCONNECTED", "terminal leeft; geen nieuwe login")
            return
        if now_s < self.next_reconnect:
            return
        self.reconnect_failures += 1
        if self.reconnect_failures == L["max_reconnect_attempts"]:
            self.tg.send(M.alert("VERBINDING BLIJFT WEG",
                                 f"{self.reconnect_failures} herstelpogingen mislukt. Volgende poging elke 5 min. "
                                 "Open posities zijn beschermd door broker-side SL/TP."))
        slow = self.reconnect_failures >= L["max_reconnect_attempts"]
        self.next_reconnect = time.time() + (300 if slow else L["reconnect_backoff_seconds"] * self.reconnect_failures)
        log.warning("Herverbinden, poging %s", self.reconnect_failures)
        self.broker.shutdown()
        self.broker.connect()

    def _news_tick(self, now) -> None:
        if not self.news:
            return
        snap = self.news.snapshot()
        if snap.updated_utc and snap.updated_utc != self._news_seen:
            self._news_seen = snap.updated_utc
            added = self.db.news(snap.headlines)
            if added:
                log.info("Nieuws: %s nieuwe koppen opgeslagen", added)
        nl = to_nl(now)
        for hhmm in self.cfg.get("news", {}).get("briefing_times_nl", []):
            key = f"briefing_{nl.date()}_{hhmm}"
            if nl.strftime("%H:%M") >= hhmm and not self.db.get(key) and snap.updated_utc:
                self.db.set(key, True)
                t = self.broker.tick() if self.broker.is_connected() else None
                title = "OCHTENDBRIEFING" if hhmm < "12:00" else "AVONDBRIEFING"
                self.tg.send(M.news_briefing(self.news, now, t.bid if t else None, title))
                if self.broker.is_connected():
                    self._send_chart_quiet(f"{title.capitalize()} · koers laatste 24 uur (M15)")

    backup_dir = None  # map voor dagelijkse DB-kopieën (main.py zet data/backups)
    BACKUPS_KEEP = 14

    def _housekeeping(self, now) -> None:
        """Dagelijkse back-up en wekelijks rapport. Raakt nooit handelsbeslissingen; fouten worden alleen gelogd."""
        nl = to_nl(now)
        if self.backup_dir is not None and nl.strftime("%H:%M") >= "06:00":
            key = f"backup_{nl.date()}"
            if not self.db.get(key):
                self.db.set(key, True)
                try:
                    self.db.backup(self.backup_dir / f"bot_{nl.date()}.sqlite")
                    for old in sorted(self.backup_dir.glob("bot_*.sqlite"))[:-self.BACKUPS_KEEP]:
                        old.unlink()
                    log.info("Back-up gemaakt: bot_%s.sqlite", nl.date())
                except Exception as e:
                    log.exception("Back-up mislukt")
                    self.db.event("WARNING", "BACKUP_FAILED", repr(e))
        if nl.strftime("%H:%M") >= "06:10" and not self.db.get(f"disk_{nl.date()}"):
            self.db.set(f"disk_{nl.date()}", True)
            try:
                import shutil
                from core.config import ROOT
                free = shutil.disk_usage(ROOT).free / 1e9
                if free < 2:
                    self.tg.send(M.alert("SCHIJF BIJNA VOL", f"Nog {free:.1f} GB vrij op de pc. Back-ups en logboek "
                                         "kunnen mislukken; ruim wat ruimte op."))
            except Exception as e:
                self.db.event("WARNING", "SCHIJFCONTROLE_FOUT", repr(e))
        keep = self.cfg.get("data", {}).get("keep_hold_signals_days", 120)
        if keep and nl.strftime("%H:%M") >= "06:05" and not self.db.get(f"prune_{nl.date()}"):
            self.db.set(f"prune_{nl.date()}", True)
            try:
                cut = iso(now - timedelta(days=keep))
                n = self.db._x("DELETE FROM signals WHERE action=? AND ts_utc<?", (HOLD, cut)).rowcount
                ncut = iso(now - timedelta(days=self.cfg.get("data", {}).get("keep_news_days", 30)))
                n += self.db._x("DELETE FROM news WHERE time_utc<?", (ncut,)).rowcount
                self.db.conn.commit()
                if n:
                    self.db.event("INFO", "OPGESCHOOND", f"{n} oude HOLD-signalen/nieuwskoppen verwijderd")
            except Exception as e:
                self.db.event("WARNING", "OPSCHONEN_FOUT", repr(e))
        if nl.weekday() == 6 and nl.strftime("%H:%M") >= "18:00":
            key = f"weekreport_{nl.date()}"
            if not self.db.get(key):
                self.db.set(key, True)
                self.tg.send(self.week_report(now))

    def week_report(self, now) -> str:
        since = now - timedelta(days=7)
        w = self.db.week_summary(iso(since))
        ev, kinds, sig = w["events"], w["kinds"], w["signals"]
        setups = [(a, o) for a, o in sig if a != HOLD]
        cnt: dict[str, int] = {}
        for a, o in setups:
            k = f"{a} {(o or '').split(':')[0].split(' ')[0]}"
            cnt[k] = cnt.get(k, 0) + 1
        lines = [M.HEADER, "", f"📊 WEEKRAPPORT {fmt_nl(since)} – {fmt_nl(now)}",
                 f"Modus: {self.mode} | strategie: {self.strategy.name}",
                 f"Beslissingen: {len(sig)} | setups: {len(setups)}" + (" (" + ", ".join(f"{k}: {v}" for k, v in sorted(cnt.items())) + ")" if cnt else ""),
                 f"Gesloten trades: {len(w['trades'])} | netto {sum(w['trades']):+.2f}",
                 f"Meldingen: {ev.get('ERROR', 0) + ev.get('CRITICAL', 0)} fout, {ev.get('WARNING', 0)} waarschuwing"]
        if kinds:
            lines.append("Soorten: " + ", ".join(f"{k} {v}×" for k, v in sorted(kinds.items(), key=lambda x: -x[1])[:6]))
        if self.s1 is not None:
            lines.append(self.s1.summary_line())
            try:
                lines.append(self.s1.ai_line())
            except Exception:
                pass
        if self.g1 is not None:
            lines.append(self.g1.summary_line())
        if self.wt is not None:
            lines.append(self.wt.summary_line())
        lines.append(self.manual.summary_line())
        try:
            from core import evidence
            lines.append(evidence.summary_line(self.db.conn))
        except Exception:
            pass
        if self.learner is not None:
            lines.append(self.learner.summary_line())
            lines += self.learner.proposals()
        try:
            n = self.db.conn.execute("SELECT COUNT(*) FROM journal WHERE ts_utc>=?", (iso(since),)).fetchone()[0]
            lines.append(f"Tradedagboek deze week: {n} notities")
        except Exception:
            pass                                   # tabel bestaat pas na de eerste /trade
        lines += [f"Nieuwskoppen opgeslagen: {w['news']}",
                  f"Veiligheidsstop: {'JA' if self.safety_stop else 'nee'} | gepauzeerd: {'ja' if self.paused else 'nee'}"]
        return "\n".join(lines)

    def _news_context(self, now) -> str:
        if not self.news or not self.news.snapshot().updated_utc:
            return ""
        sent, n = self.news.sentiment(now)
        nxt = self.news.next_event(now)
        txt = f"sentiment {sent:+.2f} ({n} koppen, observatie)"
        if nxt:
            mins = int((nxt.time_utc - now).total_seconds() // 60)
            txt += f"; volgend high-impact: {nxt.title} over {mins // 60}u{mins % 60:02d}m"
        return txt

    def _trip_safety(self, reason: str) -> None:
        if not self.safety_stop:
            self.safety_stop = True
            self.db.set("safety_stop", True)
            self.db.event("CRITICAL", "SAFETY_STOP", reason)
            self.tg.send(M.alert("VEILIGHEIDSSTOP", f"{reason}\nNieuwe trades geblokkeerd tot handmatige reset."))

    # ------------------------------------------------------------------ risico/dag
    def _day_rollover(self, now, equity: float) -> None:
        day = now.date().isoformat()  # dagelijkse limiet loopt op UTC-dag
        if self.db.get("day") != day:
            self.db.set("day", day)
            self.db.set("day_start_equity", equity)

    def _eur_rate(self, acc) -> float:
        """Accountvaluta per euro voor de €-regels van DAG: EURUSD van de broker, anders daghandel.eurusd_fallback."""
        from strategy.daghandel import eur_rate
        eur = None
        try:
            eur = self.broker.eurusd() if hasattr(self.broker, "eurusd") else None
        except Exception:
            eur = None
        ccy = getattr(acc, "currency", None) or self._acc_ccy
        return eur_rate(ccy, eur, float(self.cfg.get("daghandel", {}).get("eurusd_fallback", 1.05)))

    def _orig_sl(self, pos):
        """Oorspronkelijke stop van een botpositie uit de orders-tabel (None = onbekend)."""
        row = self.db.conn.execute(
            "SELECT sl FROM orders WHERE (ticket=? OR client_id=?) AND sl IS NOT NULL AND sl>0 "
            "ORDER BY ts_utc DESC LIMIT 1", (pos.ticket, pos.comment or "")).fetchone()
        return float(row[0]) if row else None

    def _first_lock(self, ticket: int) -> bool:
        """Eén Telegram-bericht per positie (eerste keer vastzetten); latere stapjes alleen in de log."""
        key = f"ws_gemeld_{ticket}"
        if self.db.get(key):
            return False
        self.db.set(key, True)
        return True

    @staticmethod
    def _legs_name(pos) -> str:
        parts = (pos.comment or "").split("-")
        return parts[1] if len(parts) >= 3 else "bot"

    def _ai_unlimited(self) -> bool:
        """Besluit eigenaar 15-12-2026: AI-instappen onbeperkt → AI-orders tellen niet mee voor max_trades_per_day
        (die geldt dan alleen voor G1/W3/R). Grenzen die blijven: rem AI, 15% drawdown, 2%/trade, 1 AI-positie."""
        return self.ai is not None and not self.cfg.get("ai_trader", {}).get("max_per_dag")

    def _risk_ctx(self, acc, positions, tick, status, now) -> RiskContext:
        spread_pts = (tick.spread / self.spec.point) if tick else 1e9
        return RiskContext(acc.equity, self.db.get("day_start_equity", acc.equity),
                           self.db.get("initial_equity", acc.equity),
                           len([p for p in positions if not (p.comment or "").startswith(("CGB-AI-", "CGB-AIB-"))]),
                           self.db.trades_on(now.date().isoformat(), exclude_ai=self._ai_unlimited()), spread_pts, status,
                           acc.margin_free, self.paused, self.safety_stop,
                           RiskManager.open_risk_pct(positions, acc.equity, self.spec) if self.spec else 0.0,
                           bool(acc.is_demo))

    # ------------------------------------------------------------------ posities
    def _leg_and_r(self, t):
        """Poot (uit de eigen order) en resultaat in R (t.o.v. de oorspronkelijke stop). Handmatig: geen R."""
        row = self.db.conn.execute("SELECT client_id, sl FROM orders WHERE ticket=? ORDER BY ts_utc DESC LIMIT 1",
                                   (t.ticket,)).fetchone()
        if not row:
            return "handmatig", None
        parts = (row[0] or "").split("-")
        leg = parts[1] if len(parts) >= 3 and parts[1] in LEGS else "bot"
        risk = abs(t.price_open - row[1]) if row[1] else 0
        if not risk:
            return leg, None
        sign = 1 if t.side == "BUY" else -1
        return leg, round(sign * (t.price_close - t.price_open) / risk, 2)

    DEAL_WACHT_S = 120   # zo lang opnieuw naar de deal-info van een verdwenen positie vragen
    SVS_POGING_S = 120   # zo lang blijven proberen een winstpositie te sluiten na een verlies-stop

    def _sync_positions(self, positions) -> None:
        current = {p.ticket for p in positions}
        nu = time.monotonic()
        for ticket in (self.known_tickets - current) | set(self._deal_wacht):
            t = self.broker.closed_trade(ticket)
            if t:
                self._deal_wacht.pop(ticket, None)
                self._record_close(t)
                if t.close_reason == "SL" and t.profit + (t.commission or 0.0) + (t.swap or 0.0) < 0:
                    self._svs_oorzaak.append(t)
            elif ticket not in self._deal_wacht:
                self._deal_wacht[ticket] = nu + self.DEAL_WACHT_S
                self.db.event("WARN", "CLOSE_UNKNOWN", f"ticket {ticket} verdwenen zonder deal-info; wordt herhaald")
            elif nu > self._deal_wacht[ticket]:
                self._deal_wacht.pop(ticket)
        for ticket in current - self.known_tickets:
            self.db.event("INFO", "POSITION_SEEN", f"ticket {ticket}")
        self.known_tickets = current

    def _sluit_winst_na_stop(self, positions, status) -> bool:
        """Regel eigenaar 23-12-2026: raakt de stop-loss van een botpositie met VERLIES (netto < 0), dan worden alle
        botposities die op dat moment netto in de winst staan direct gesloten. Een stop die winst vastzet telt niet.
        Handmatige trades (ander magic) blijven ongemoeid. Mislukt sluiten, dan elke ronde opnieuw (max. 2 minuten).
        Geeft True als er iets is gesloten."""
        from strategy.winststop import ProfitLock
        oorzaak, self._svs_oorzaak = self._svs_oorzaak, []
        cfg = self.cfg.get("sluit_winst_na_stop", {})
        if not cfg.get("enabled", False) or self.mode != "AUTO_DEMO":
            self._svs_open.clear()
            return False
        nu = time.monotonic()
        winst = {p.ticket: p for p in positions if p.magic == self.magic and ProfitLock.net_usd(p) > 0}
        if oorzaak:
            kanten = {t.side for t in oorzaak} if cfg.get("richting", "alle") == "zelfde" else {BUY, SELL}
            for ticket, p in winst.items():
                if p.side in kanten:
                    self._svs_open.setdefault(ticket, nu + self.SVS_POGING_S)
            self.db.event("INFO", "STOPVERLIES", f"verlies-stop {[t.ticket for t in oorzaak]} → te sluiten: "
                                                  f"{sorted(self._svs_open)}")
        if not self._svs_open:
            return False
        dicht, mislukt = [], []
        for ticket, tot in list(self._svs_open.items()):
            p = winst.get(ticket)
            if p is None:                       # al gesloten of niet meer in de winst: eigen stop blijft gelden
                self._svs_open.pop(ticket)
                continue
            r = self.broker.close_position(p, f"{self.prefix}-stopverlies") if status == market.OPEN else None
            if r is not None and r.ok:
                self._svs_open.pop(ticket)
                dicht.append(p)
                self.db.event("INFO", "STOPVERLIES_DICHT", f"ticket {ticket} {p.side} {p.volume} netto "
                                                           f"±{ProfitLock.net_usd(p):+.2f}")
            elif nu > tot:
                self._svs_open.pop(ticket)
                why = "markt niet open" if r is None else f"{r.status} {r.retcode} {r.message}"
                mislukt.append(f"ticket {ticket}: {why}")
                self.db.event("ERROR", "STOPVERLIES_MISLUKT", mislukt[-1])
        if dicht:
            self.tg.send(f"{M.HEADER}\n\n🧯 Stop-loss met verlies geraakt → {len(dicht)} winstpositie(s) gesloten\n"
                         + "\n".join(f"• {self._legs_name(p)} {p.side} {p.volume} @ {p.price_open:.2f} · "
                                     f"±{ProfitLock.net_usd(p):+.2f} netto" for p in dicht))
        if mislukt:
            self.tg.send(M.alert("SLUITEN NA VERLIES-STOP MISLUKT", "\n".join(mislukt)
                                 + "\nDe eigen stop-loss blijft actief; controleer de positie in MT5."))
        return bool(dicht)

    def _record_close(self, t, live: bool = True) -> tuple:
        """Eén gesloten botpositie vastleggen (trades-tabel, opruimen, AI-rem). live=False: herstel na herstart —
        geen los Telegram-bericht en geen nieuw AI-instapmoment (verouderd); de aanroeper stuurt één samenvatting."""
        self.db.trade(t)
        leg, r = self._leg_and_r(t)
        if self.guard is not None:
            self.guard.forget(t.ticket)
        if self.lock is not None:
            self.lock.forget(t.ticket)
        dl = self._day_leg(leg)
        if dl is not None:
            try:   # netto resultaat in euro's bijhouden (dagverlies + blokkade bij −€50 opgeteld), per poot apart
                net = t.profit + (t.commission or 0.0) + (t.swap or 0.0)
                dl.record_close(t.ticket, net / self._eur_rate(None), t.close_utc)
                dl.forget(t.ticket)
            except Exception:
                log.exception("%s-boekhouding mislukt", leg)
        for k in (f"ws_gemeld_{t.ticket}", f"sl_alarm_{t.ticket}", f"sl_fout_{t.ticket}"):
            self.db._x("DELETE FROM state WHERE key=?", (k,))
        if live:
            self.tg.send(M.closed_msg(t, self.is_demo, leg, r))
            for ai in (self.ai, self.ai_b):   # besluit eigenaar 15-12: na elke gesloten positie direct opnieuw kijken
                if ai is not None:
                    ai.trigger(utc_now(), {"poot": leg, "richting": t.side, "resultaat_r": r,
                                           "sluitreden": t.close_reason, "prijs": t.price_close})
        if self.ai is not None:
            try:
                from core import evidence
                bt = evidence.bot_trades(self.db.conn)
                self.ai.check_brake(bt.get("AI", []))
                if self.ai_b is not None:
                    self.ai_b.check_brake(bt.get("AIB", []))
            except Exception:
                log.exception("AI-rem controle mislukt")
        return leg, r

    RECONCILE_DAYS = 14   # standaard terugkijkperiode als er geen open order zonder trade bekend is

    def _reconcile_closed(self) -> list:
        """GAP 6: posities die sloten terwijl de bot uit stond, alsnog vastleggen. Kandidaten = gesloten botposities uit
        de dealhistorie van de broker + gevulde eigen orders zonder trade-regel. Nooit dubbel (bestaand ticket wordt
        overgeslagen), één samenvattend Telegram-bericht."""
        try:
            rows = self.db.conn.execute(
                "SELECT ticket, ts_utc FROM orders WHERE status='FILLED' AND ticket IS NOT NULL").fetchall()
            have = {r[0] for r in self.db.conn.execute("SELECT ticket FROM trades").fetchall()}
            missing_orders = {(int(t), ts) for t, ts in rows if t not in have}
            since = utc_now() - timedelta(days=self.RECONCILE_DAYS)
            for _, ts in missing_orders:
                try:
                    since = min(since, parse_iso(ts))
                except Exception:
                    pass
            cand = {t for t, _ in missing_orders}
            hist = self.broker.closed_position_tickets(self.magic, since) \
                if hasattr(self.broker, "closed_position_tickets") else None
            if hist is None:
                self.db.event("WARNING", "HERSTEL_GESLOTEN", "dealhistorie niet beschikbaar; alleen orders-tabel gebruikt")
            cand |= set(hist or [])
            cand -= have
            cand -= self.known_tickets          # nog open: wordt normaal gevolgd
            done = []
            for ticket in sorted(cand):
                t = self.broker.closed_trade(ticket)
                if t is None:
                    continue
                if self.db.conn.execute("SELECT 1 FROM trades WHERE ticket=?", (t.ticket,)).fetchone():
                    continue
                leg, r = self._record_close(t, live=False)
                done.append((t, leg, r))
                self.db.event("INFO", "HERSTEL_GESLOTEN", f"ticket {t.ticket} {t.side} {t.volume} "
                              f"{t.close_reason} {t.profit:+.2f} (gesloten terwijl bot uit stond)")
            if done:
                lines = [f"• {t.ticket} {leg} {t.side} {t.volume} · {t.close_reason} · {t.profit:+.2f}"
                         + (f" ({r:+.2f}R)" if r is not None else "") for t, leg, r in done]
                self.tg.send(f"{M.HEADER}\n\n🔁 {len(done)} positie(s) gesloten terwijl de bot uit stond — alsnog "
                             f"vastgelegd ({'DEMO' if self.is_demo else 'LIVE'}):\n" + "\n".join(lines)
                             + f"\nTotaal: {sum(t.profit for t, _, _ in done):+.2f}")
            return done
        except Exception as e:
            log.exception("Herstel gesloten posities mislukt")
            self.db.event("ERROR", "HERSTEL_GESLOTEN_FOUT", repr(e))
            return []

    # ------------------------------------------------------------------ live-blokkade (GAP 1)
    def _account_ok(self, acc, waar: str) -> bool:
        """Vers opgehaald account controleren: demo EN (als MT5_LOGIN is ingesteld) hetzelfde loginnummer.
        Zo niet: is_demo uit (modus valt terug naar SIGNAL_ONLY), event + Telegram (één keer per reden) en een
        veiligheidsstop als er net een order zou worden verstuurd of als het account TIJDENS het draaien (lus / na
        herverbinden) van een toegestaan demo-account wisselde in AUTO_DEMO. Bij de start blijft het gedrag als
        voorheen: alleen SIGNAL_ONLY (een bewust live-account in SIGNAL_ONLY blijft dus signalen krijgen)."""
        want = str(self.cfg.get("secrets", {}).get("MT5_LOGIN") or "").strip()
        reason = None
        if acc is None:
            reason = "accountinformatie ontbreekt"
        elif not acc.is_demo:
            reason = f"account {acc.login} @ {acc.server} is GEEN demo-account"
        elif want and str(acc.login) != want:
            reason = f"ingelogd account {acc.login} is niet het ingestelde MT5_LOGIN"
        if reason is None:
            self.is_demo = True
            self._account_alarm = None
            return True
        if acc is None and waar in ("lus", "na herverbinden"):
            return False                         # verbindingsprobleem: lus handelt dat zelf af (DISCONNECTED)
        was_demo, self.is_demo = self.is_demo, False
        if waar == "start":
            self.db.event("WARNING", "ACCOUNT_NIET_TOEGESTAAN", f"start: {reason}")
            return False
        if getattr(self, "_account_alarm", None) != reason:
            self._account_alarm = reason
            self.db.event("CRITICAL", "ACCOUNT_NIET_TOEGESTAAN", f"{waar}: {reason}")
            self.tg.send(M.alert("LIVE-BLOKKADE: ACCOUNT NIET TOEGESTAAN",
                                 f"{reason} ({waar}).\nAutomatische orders geweigerd; AUTO_LIVE blijft geblokkeerd."))
        if waar == "vlak voor order" or (was_demo and self.config_mode == "AUTO_DEMO"):
            self._trip_safety(f"Account niet toegestaan ({waar}): {reason}")
        return False

    # ------------------------------------------------------------------ SL-bewaking (GAP 4)
    SL_AFSTAND_USD = 15.0   # zelfde standaardafstand als _noodstop

    def _guard_stops(self, positions, tick) -> list:
        """Elke ronde: BOTpositie (magic) zonder stop-loss → één alarm per ticket en stop herstellen. Eerst de
        oorspronkelijke stop uit de orders-tabel; is die onbekend of al gepasseerd, dan een beschermende stop op
        afstand van de actuele koers (zoals _noodstop). Handmatige trades worden nooit aangeraakt; een bestaande
        stop wordt nooit verplaatst (alleen sl == 0)."""
        out = []
        for p in positions:
            if p.magic != self.magic or p.sl:
                continue
            key = f"sl_alarm_{p.ticket}"
            if not self.db.get(key):
                self.db.set(key, True)
                self.db.event("CRITICAL", "SL_ONTBREEKT", f"botpositie {p.ticket} {p.side} {p.volume} zonder stop-loss")
                self.tg.send(M.alert("STOP-LOSS ONTBREEKT",
                                     f"Botpositie {p.ticket} {p.side} {p.volume} @ {p.price_open:.2f} heeft GEEN "
                                     "stop-loss. De bot zet hem terug."))
            if tick is None or self.spec is None:
                continue
            row = self.db.conn.execute(
                "SELECT sl FROM orders WHERE (ticket=? OR client_id=?) AND sl IS NOT NULL AND sl>0 "
                "ORDER BY ts_utc DESC LIMIT 1", (p.ticket, p.comment or "")).fetchone()
            orig = float(row[0]) if row else None
            pt = self.spec.point or 0.01
            minimum = (self.spec.stops_level_points or 0) * pt + (tick.ask - tick.bid)
            if orig is not None and ((p.side == BUY and orig < tick.bid - minimum)
                                     or (p.side == SELL and orig > tick.ask + minimum)):
                sl, why = round(orig, self.spec.digits), "oorspronkelijke stop"
            else:
                d = max(self.SL_AFSTAND_USD, minimum + pt)
                sl = round(tick.bid - d, self.spec.digits) if p.side == BUY else round(tick.ask + d, self.spec.digits)
                why = "beschermende stop (oorspronkelijke " + ("onbekend" if orig is None else f"{orig} al gepasseerd") + ")"
            r = self.broker.modify_sl(p, sl)
            out.append((p.ticket, sl, r.ok, why))
            if r.ok:
                self.db.event("WARNING", "SL_HERSTELD", f"ticket {p.ticket} {p.side} → stop {sl} ({why})")
                self.tg.send(f"{M.HEADER}\n\n🛡️ Stop-loss hersteld: ticket {p.ticket} {p.side} {p.volume} → {sl:.2f}\n{why}")
            elif not self.db.get(f"sl_fout_{p.ticket}"):
                self.db.set(f"sl_fout_{p.ticket}", True)
                self.db.event("ERROR", "SL_HERSTEL_MISLUKT", f"ticket {p.ticket} → {sl}: {r.status} {getattr(r, 'message', '')}")
                self.tg.send(M.alert("STOP-LOSS HERSTEL MISLUKT",
                                     f"Ticket {p.ticket}: {r.status} {getattr(r, 'message', '')}. Bot blijft het elke ronde "
                                     "proberen; controleer de positie in MT5."))
        return out

    def _resolve_pending(self, positions, now) -> None:
        """Onopgeloste orders (PENDING/UNKNOWN) verifiëren. Niet alleen op comment == client_id (brokers kunnen de
        comment inkorten/overschrijven), maar ook op orderticket en via de broker-orderhistorie (order_lookup).
        Zolang er niets is vastgesteld blijft de status PENDING/UNKNOWN en blokkeert _execute nieuwe orders."""
        for cid, ts, oticket, side, req in self.db.pending_orders():
            info = None
            try:
                info = self.broker.order_lookup(cid, oticket)
            except Exception:
                log.exception("order_lookup mislukt voor %s", cid)
            ids = {x for x in (oticket, (info or {}).get("position")) if x}
            match = [p for p in positions if p.comment == cid or p.ticket in ids]
            if match:
                p = match[0]
                fp = (info or {}).get("price") or p.price_open
                self.db.order_update(cid, "FILLED", p.ticket, p.price_open, detail="geverifieerd na herstart/time-out",
                                     filled_price=fp, filled_volume=(info or {}).get("volume") or p.volume,
                                     slippage_usd=signed_slippage(side, req, fp), category="DONE")
                self.known_tickets.add(p.ticket)
            elif info and info.get("state") in ("FILLED", "PARTIAL") and info.get("position"):
                # Gevuld volgens de historie, maar positie al weg (bijv. direct SL): vastleggen zodat de
                # positiesynchronisatie de gesloten trade ophaalt.
                pid, fp = info["position"], info.get("price")
                self.db.order_update(cid, "FILLED", pid, fp, detail="geverifieerd via orderhistorie (positie al gesloten)",
                                     filled_price=fp, filled_volume=info.get("volume"),
                                     slippage_usd=signed_slippage(side, req, fp),
                                     category="PARTIAL" if info["state"] == "PARTIAL" else "DONE")
                self.known_tickets.add(pid)
            elif info and info.get("state") in ("CANCELED", "REJECTED", "EXPIRED"):
                self.db.order_update(cid, "NOT_FILLED", detail=f"broker-historie: {info['state']}", category="NOT_FILLED")
            elif info and info.get("state") == "PENDING":
                continue                                    # nog in behandeling bij de broker: blijven blokkeren
            elif now - parse_iso(ts) > timedelta(seconds=60):
                self.db.order_update(cid, "NOT_FILLED", detail="geen positie gevonden na 60s", category="NOT_FILLED")

    # ------------------------------------------------------------------ signalen
    def _handle_signal(self, sig: Signal, tick, acc, positions, ctx) -> None:
        mode = self.mode
        if sig.action == HOLD:
            key = sig.meta.get("leg") or "-"          # alleen opslaan bij een NIEUWE reden (scheelt ±2.900 regels/dag)
            if self._last_hold.get(key) != (sig.reason, mode):
                self._last_hold[key] = (sig.reason, mode)
                self.db.signal(sig, mode, "HOLD")
            return
        aleg = sig.meta.get("leg")
        if sig.action == CLOSE and aleg in ("AI", "AIB") and len(self._ai_positions(positions, aleg)) > 1:
            for p in self._ai_positions(positions, aleg):   # AI 'SLUIT' met meerdere posities: alles van die variant dicht
                self._handle_signal(Signal(CLOSE, sig.reason, sig.candle_utc, meta={"leg": aleg, "_ticket": p.ticket}),
                                    tick, acc, [p], ctx)
            return
        if sig.action == CLOSE:
            leg = sig.meta.get("leg")
            target = self._legs(positions).get(leg) if leg else (positions[0] if positions else None)
            if mode == "AUTO_DEMO" and target is not None:
                r = self.broker.close_position(target, f"{self.prefix}-close")
                self.db.signal(sig, mode, f"CLOSE {r.status}")
                if not r.ok:
                    self.tg.send(M.alert("SLUITEN MISLUKT", f"{r.status} {r.retcode} {r.message}"))
                else:
                    p0 = target
                    self.tg.send(f"{M.HEADER}\n\n✅ Positie GESLOTEN door de bot: {p0.side} {p0.volume} @ {p0.price_open:.2f}"
                                 f" · resultaat ≈ {p0.profit:+.2f}\nReden: {sig.reason}")
                    self._send_chart_quiet("Grafiek bij sluiting (M15)")
            else:
                self.db.signal(sig, mode, "CLOSE voorgesteld")
                if mode == "SIGNAL_ONLY":
                    self.tg.send(f"{M.HEADER}\n\nSignaal: CLOSE (voorgesteld)\nReden: {sig.reason}")
            return

        now = utc_now()
        ctxt = self._news_context(now)
        if ctxt:
            sig.meta["news"] = ctxt
        if mode == "READ_ONLY":
            self.db.signal(sig, mode, "geregistreerd")
            return
        if self.news:
            ev = self.news.blackout(now)
            if ev:
                self.db.signal(sig, mode, f"GEBLOKKEERD: nieuws-blackout {ev.title} {iso(ev.time_utc)}")
                self._release(sig)
                log.info("Signaal %s geblokkeerd door nieuws: %s", sig.action, ev.title)
                return

        decision = self.risk.check_new_trade(ctx)
        price = tick.ask if sig.action == BUY else tick.bid
        dl = self._day_leg(sig.meta.get("leg"))
        if dl is not None:
            self._handle_dag(sig, tick, acc, price, decision, mode, dl)
            return
        sl, tp = self._levels(sig, price)
        ai_pct = None
        if sig.meta.get("leg") in ("AI", "AIB"):
            # besluit eigenaar 15-12-2026: max 5 (15:58: 10) AI-posities, samen max 6% risico, elke positie klein
            # (risico_per_positie_pct) en passend in de vrije marge; nooit groter dan een normale 2%-positie.
            # 17-12: variant B heeft een eigen positieplafond; het risicoplafond (6%) geldt voor A en B SAMEN.
            ac = {**self.cfg.get("ai_trader", {}), **(self.cfg.get("ai_trader_b", {}) if sig.meta.get("leg") == "AIB" else {})}
            mine = self._ai_positions(positions, sig.meta.get("leg"))
            # het plafond van 3 geldt voor G1/W3/R; de AI heeft een eigen plafond
            decision.reasons = [r for r in decision.reasons if r != "Maximaal aantal botposities bereikt"]
            if len(mine) >= int(ac.get("max_posities", 1)):
                decision.reasons.append(f"max {ac.get('max_posities', 1)} AI-posities bereikt")
            both = self._ai_positions(positions) + self._ai_positions(positions, "AIB")
            # veiligheid (eigenaar 24-12-2026 16:14, na evaluatie: AI en AIB stapten 36 van 42 keer tegelijk in hetzelfde
            # idee in): AI en AIB SAMEN max 'max_samen_per_richting' (standaard 3) open posities in dezelfde richting.
            cap = int(self.cfg.get("ai_trader", {}).get("max_samen_per_richting", 3))
            same = sum(1 for x in both if getattr(x, "side", None) == sig.action)
            if same >= cap:
                decision.reasons.append(f"AI + AIB samen al {same} {sig.action} open (max {cap} per richting)")
            left = float(ac.get("max_risico_totaal_pct", 2.0)) - RiskManager.open_risk_pct(both, acc.equity, self.spec)
            if left < 0.2:
                decision.reasons.append(f"AI-risicoplafond bereikt (nog {max(0.0, left):.2f}% vrij)")
            decision.allowed = not decision.reasons
            ai_pct = max(0.0, min(left, float(ac.get("risico_per_positie_pct", left))))
        vol, risk_money, why = self.risk.position_size(acc.equity, price, sl, self.spec, ai_pct)
        if sig.meta.get("leg") in ("AI", "AIB") and vol is not None:
            vol, risk_money, why = self._fit_margin(sig.action, vol, risk_money, acc, price, sl)
        if not decision.allowed or vol is None:
            reasons = decision.reasons + ([] if vol is not None else [why])
            self.db.signal(sig, mode, "GEBLOKKEERD: " + "; ".join(reasons))
            self._release(sig)
            log.info("Signaal %s geblokkeerd: %s", sig.action, reasons)
            return
        risk_pct = risk_money / acc.equity * 100

        if mode == "SIGNAL_ONLY":
            self.db.signal(sig, mode, "VOORGESTELD")
            if self._buttons_on():
                self._offer_buttons(sig, price, vol, risk_pct)
            else:
                self.tg.send(M.signal_msg(sig, "VOORGESTELD (geen order)", self.symbol, self.is_demo, vol, risk_pct))
            self._send_chart_quiet(f"Grafiek bij signaal {sig.action} (M15)")
            return

        # ---- AUTO_DEMO
        self._execute(sig, vol, sl, tp, risk_pct, mode)

    def _day_leg(self, leg):
        """DagLeg-object (DAG of AIDAG) bij een poot, anders None."""
        return {"DAG": self.dag, "AIDAG": self.aidag}.get(leg) if leg else None

    def _handle_dag(self, sig: Signal, tick, acc, price: float, decision, mode: str, dl=None) -> None:
        """DAG/AIDAG-instap: vast volume (volume_lot), stop = €-verlies incl. kosten, geen TP. Gewone risico-
        controles blijven: nieuws (al gedaan), risicobesluit (spread, posities, drawdown, pauze, veiligheidsstop),
        positiegrootte-check (budget/brokerminimum), marge en demo-account in _execute. AIDAG valt NIET onder de
        AI-grenzen (max_posities, AI-risicoplafond): die worden hier niet toegepast."""
        from risk.risk_manager import loss_per_lot
        dl = dl or self.dag
        lv = dl.levels(sig.action, price, tick.spread, self.spec, self._eur_rate(acc))
        reasons = list(decision.reasons)
        vol, risk_money = dl.volume, 0.0
        if lv is None:
            reasons.append(f"{dl.leg}: stopafstand voor €-verlies niet te berekenen (kosten te hoog?)")
        else:
            sl, tp = lv
            v_ok, _, why = self.risk.position_size(acc.equity, price, sl, self.spec)
            if v_ok is None:
                reasons.append(why)
            vmin = max(self.spec.volume_min, 0.01)
            if vol < vmin - 1e-9 or vol > self.spec.volume_max + 1e-9:
                reasons.append(f"{dl.leg}-volume {vol} buiten de brokergrenzen ({vmin}–{self.spec.volume_max})")
            risk_money = loss_per_lot(price, sl, self.spec) * vol
            sig.entry_ref, sig.sl, sig.tp = price, sl, tp
        if reasons:
            self.db.signal(sig, mode, "GEBLOKKEERD: " + "; ".join(reasons))
            self._release(sig)
            log.info("%s-signaal %s geblokkeerd: %s", dl.leg, sig.action, reasons)
            return
        risk_pct = risk_money / acc.equity * 100
        if mode == "SIGNAL_ONLY":                      # geen knoppen: een knop-order zou de €-stop niet volgen
            self.db.signal(sig, mode, "VOORGESTELD")
            self.tg.send(M.signal_msg(sig, "VOORGESTELD (geen order)", self.symbol, self.is_demo, vol, risk_pct))
            return
        self._execute(sig, vol, sig.sl, sig.tp, risk_pct, mode)

    def _veiligheid_reset(self, folder) -> bool:
        """EENMALIG, op uitdrukkelijk verzoek van de eigenaar (bestand data/VEILIGHEID_RESET): veiligheidsstop, pauze en
        modus-override opheffen en de drawdown-referentie op het HUIDIGE vermogen zetten (schone demo-start).
        Alleen op een toegestaan demo-account. De plafonds zelf (core/config.py, settings) veranderen NIET."""
        import json as _json
        flag = folder / "VEILIGHEID_RESET"
        try:
            req = _json.loads(flag.read_text(encoding="utf-8") or "{}")
        except ValueError:
            req = {}
        flag.unlink()
        acc = self.broker.account()
        if acc is None or not acc.is_demo or not self._account_ok(acc, "veiligheidsreset"):
            self.db.event("WARNING", "VEILIGHEID_RESET", "geweigerd: geen (toegestaan) demo-account")
            self.tg.send(M.alert("RESET GEWEIGERD", "Veiligheidsreset alleen op het toegestane demo-account."))
            return False
        oud = self.db.get("initial_equity")
        self.safety_stop = False
        self.paused = False
        self.db.set("safety_stop", False)
        self.db.set("paused", False)
        self.db.set("mode_override", None)
        self.db.set("initial_equity", acc.equity)
        why = str(req.get("door", "eigenaar"))[:120]
        self.db.event("WARN", "MANUAL_RESET",
                      f"veiligheidsstop opgeheven ({why}); drawdown-referentie {oud} → {acc.equity:.2f}")
        (folder / "VEILIGHEID_RESET_KLAAR").write_text(
            _json.dumps({"tijd_utc": iso(utc_now()), "oude_referentie": oud, "nieuwe_referentie": acc.equity}),
            encoding="utf-8")
        dd = self.risk.cfg.get("max_total_drawdown_pct")
        self.tg.send(f"{M.HEADER}\n\n✅ Veiligheidsstop opgeheven op verzoek van de eigenaar ({why}).\n"
                     f"Drawdown wordt nu gemeten vanaf {acc.equity:.2f} {acc.currency} (was {oud}).\n"
                     f"Plafonds ongewijzigd (max drawdown {dd}%). Modus: {self.mode}.")
        return True

    def _noodstop(self, folder) -> list[dict]:
        """EENMALIG, op uitdrukkelijk verzoek van de eigenaar (data/NOODSTOP, JSON met ticketnummers): zet een stop-loss
        op posities die GEEN stop hebben (ook handmatige, alleen de genoemde tickets). Nooit sluiten of openen, nooit een
        bestaande stop verruimen. SELL: stop = vraagprijs + afstand; BUY: bied − afstand (min. brokerafstand)."""
        import json as _json
        flag = folder / "NOODSTOP"
        try:
            req = _json.loads(flag.read_text(encoding="utf-8") or "{}")
        except ValueError:
            req = {}
        flag.unlink()
        tickets = {int(t) for t in req.get("tickets", [])}
        dist = float(req.get("afstand_usd", 15.0))
        tick = self.broker.tick()
        out = []
        if not tickets or tick is None:
            out.append({"fout": "geen tickets of geen koers"})
        else:
            allpos = {p.ticket: p for p in self.broker.positions(self.magic) + self.broker.manual_positions(self.magic)}
            pt = self.spec.point or 0.01
            minimum = (self.spec.stops_level_points or 0) * pt + (tick.ask - tick.bid)
            for t in sorted(tickets):
                p = allpos.get(t)
                if p is None:
                    out.append({"ticket": t, "resultaat": "niet (meer) open"})
                    continue
                if p.sl:
                    out.append({"ticket": t, "resultaat": f"heeft al een stop ({p.sl}); niet aangeraakt"})
                    continue
                d = max(dist, minimum + pt)
                sl = round(tick.ask + d, self.spec.digits) if p.side == SELL else round(tick.bid - d, self.spec.digits)
                r = self.broker.modify_sl(p, sl)
                out.append({"ticket": t, "kant": p.side, "lot": p.volume, "stop": sl, "resultaat": r.status,
                            "melding": getattr(r, "message", "")})
                self.db.event("WARNING" if r.ok else "ERROR", "NOODSTOP",
                              f"ticket {t} {p.side} {p.volume} → stop {sl}: {r.status} {getattr(r, 'message', '')}")
        (folder / "NOODSTOP_KLAAR").write_text(_json.dumps(out, ensure_ascii=False), encoding="utf-8")
        lines = [f"• {o.get('ticket', '')} {o.get('kant', '')} {o.get('lot', '')} → stop {o.get('stop', '-')}: "
                 f"{o.get('resultaat', o.get('fout'))}" for o in out]
        self.tg.send("🛑 NOODSTOP (op verzoek eigenaar): stop-loss gezet op posities zonder stop\n" + "\n".join(lines))
        return out

    def _fit_margin(self, side, vol, risk_money, acc, price, sl):
        """AI-positie verkleinen tot ze in de vrije marge past, met een vaste buffer (eigenaar 15-12: 10 kleine
        posities). Buffer = ai_trader.marge_reserve_pct van het vermogen blijft altijd vrij (geen gedwongen sluiting)."""
        mpl = self.broker.margin_per_lot(side)
        if not mpl:
            return vol, risk_money, "OK"
        reserve = acc.equity * float(self.cfg.get("ai_trader", {}).get("marge_reserve_pct", 20)) / 100
        room = acc.margin_free - reserve
        step = self.spec.volume_step or 0.01
        fit = int(max(0.0, room) / mpl / step + 1e-9) * step
        vmin = max(self.spec.volume_min, 0.01)
        if fit < vmin - 1e-9:
            return None, 0.0, (f"te weinig vrije marge voor nog een AI-positie (vrij {acc.margin_free:.0f}, buffer "
                               f"{reserve:.0f}, nodig {mpl * vmin:.0f} voor {vmin} lot)")
        if fit < vol:
            per_lot = risk_money / vol
            vol = round(fit, 2)
            return vol, vol * per_lot, "OK (verkleind voor marge)"
        return vol, risk_money, "OK"

    def _execute(self, sig: Signal, vol, sl, tp, risk_pct, mode: str) -> bool:
        """Plaatst een marktorder met verplichte SL/TP en verifieert die bij de broker. Alleen demo."""
        if not self.is_demo:
            self.db.signal(sig, mode, "GEBLOKKEERD: geen demo-account")
            return False
        if not self._account_ok(self.broker.account(), "vlak voor order"):   # nooit op een gecachte waarde vertrouwen
            self.db.signal(sig, mode, "GEBLOKKEERD: account niet (meer) toegestaan (geen demo / niet MT5_LOGIN)")
            return False
        if self.db.pending_orders_with_ts():
            self.db.signal(sig, mode, "GEBLOKKEERD: onopgeloste eerdere order")
            self._release(sig)
            return False
        ok, mmsg = self.broker.check_margin(sig.action, vol)
        if not ok:
            self.db.signal(sig, mode, f"GEBLOKKEERD: {mmsg}")
            self._release(sig)
            return False
        leg = sig.meta.get("leg")
        cid = f"{self.prefix}-{leg}-{uuid.uuid4().hex[:8]}" if leg else f"{self.prefix}-{uuid.uuid4().hex[:10]}"
        self.db.order_intent(cid, sig.action, vol, sl, tp)  # eerst vastleggen, dan versturen
        self.tg.send(M.signal_msg(sig, "INGEDIEND", self.symbol, self.is_demo, vol, risk_pct))
        if not self._account_ok(self.broker.account(), "vlak voor order"):   # laatste controle direct vóór verzenden
            self.db.order_update(cid, "NOT_SENT", detail="account niet toegestaan vlak voor verzenden")
            self.db.signal(sig, mode, "GEBLOKKEERD: account niet (meer) toegestaan vlak voor verzenden")
            return False
        t0 = self.broker.tick()                               # terugval voor de gevraagde koers
        r = self.broker.market_order(sig.action, vol, sl, tp, self.magic, cid)
        req = r.req_price or ((t0.ask if sig.action == BUY else t0.bid) if t0 else None)
        # Werkelijke brokerstatus controleren — nooit blind vertrouwen op de respons. Matchen op comment, orderticket
        # of positieticket uit het antwoord (een broker kan de comment inkorten of overschrijven).
        ids = {x for x in (r.ticket, r.position) if x}
        live = [p for p in self.broker.positions(self.magic) if p.comment == cid or p.ticket in ids]
        if live:
            p = live[0]
            fp = r.price or p.price_open
            fv = r.volume or p.volume
            partial = bool(r.partial) or (fv + 1e-9 < vol)
            detail = "geverifieerd" + (f"; GEDEELTELIJK gevuld {fv} van {vol} lot" if partial else "")
            self.db.order_update(cid, "FILLED", p.ticket, p.price_open, r.retcode, detail, req_price=req,
                                 filled_price=fp, filled_volume=fv, slippage_usd=signed_slippage(sig.action, req, fp),
                                 order_ticket=r.ticket, category="PARTIAL" if partial else "DONE")
            if partial:
                self.db.event("WARNING", "ORDER_PARTIAL", f"{cid}: {fv} van {vol} lot gevuld (rest vervalt)")
            self.known_tickets.add(p.ticket)
            self.db.signal(sig, mode, f"UITGEVOERD ticket {p.ticket}")
            self.tg.send(M.signal_msg(Signal(sig.action, sig.reason, sig.candle_utc, sig.entry_ref, p.sl, p.tp),
                                      "UITGEVOERD", self.symbol, self.is_demo, p.volume, risk_pct,
                                      p.price_open, p.ticket))
            self._send_chart_quiet(f"Grafiek bij uitgevoerde {sig.action} ticket {p.ticket} (M15)")
            if self.cfg.get("pushmeldingen", {}).get("enabled", True):
                try:   # instapmelding op de telefoon (ook vergrendeld scherm); mag de bot nooit hinderen
                    from datetime import timedelta
                    from core import webpush
                    now = utc_now()
                    lt = getattr(self, "_live_prev", None) or {}
                    webpush.send_async(webpush.order_payload(
                        sig.action, cid.split("-")[1] if cid.count("-") >= 2 else "bot", p.price_open, p.sl, p.tp,
                        to_nl(now).strftime("%H:%M"), to_nl(now + timedelta(minutes=15)).strftime("%H:%M"),
                        lt.get("kort") or "—", lt.get("middellang") or "—"))
                except Exception:
                    log.warning("Pushmelding niet verstuurd", exc_info=True)
            return True
        elif r.status == "REJECTED":
            cat = r.category or "REJECT"
            self.db.order_update(cid, "REJECTED", retcode=r.retcode, detail=r.message, req_price=req,
                                 order_ticket=r.ticket, category=cat)
            self.db.signal(sig, mode, f"AFGEWEZEN {r.retcode} {cat}")
            extra = " (koers gewijzigd; geen automatische herhaling)" if cat in ("REQUOTE", "PRICE_CHANGED", "PRICE_OFF") else ""
            self.tg.send(M.alert("ORDER AFGEWEZEN", f"{r.retcode} {cat} {r.message}{extra}"))
            return False
        else:
            self.db.order_update(cid, "UNKNOWN", retcode=r.retcode, detail=r.message, req_price=req,
                                 order_ticket=r.ticket or r.position, category=r.category or "ONBEKEND")
            self.db.signal(sig, mode, "ONBEKEND — verificatie volgt")
            self.tg.send(M.alert("ORDERSTATUS ONBEKEND", "Geen nieuwe orders tot de status is geverifieerd."))
        return False

    # ------------------------------------------------------------------ Telegram-knoppen (alleen demo)
    def _buttons_on(self) -> bool:
        return bool(self.cfg.get("telegram_buttons", {}).get("enabled")) and self.is_demo

    def _offer_buttons(self, sig: Signal, price: float, vol, risk_pct) -> None:
        pid = uuid.uuid4().hex[:8]
        expiry = utc_now() + timedelta(seconds=int(self.cfg.get("telegram_buttons", {}).get("expiry_seconds", 300)))
        sl, tp = self._levels(sig, price)
        text = M.button_signal_msg(sig, self.symbol, price, sl, tp, vol, risk_pct, expiry)
        mid = self.tg.send_buttons(text, M.button_rows(sig.action, vol, pid))
        self.db.set("btn_pending", {"id": pid, "action": sig.action, "reason": sig.reason,
                                    "candle": iso(sig.candle_utc) if sig.candle_utc else None,
                                    "entry_ref": sig.entry_ref, "sl": sig.sl, "tp": sig.tp, "price": price,
                                    "created": iso(utc_now()), "msg_id": mid, "used": False})

    def _dash_orders(self, now, tick) -> None:
        """Handmatige orders van de eigenaar via het dashboard (eigenaar 16-12-2026 18:31: koop/verkoop/sluiten vanuit
        het dashboard). Het dashboard schrijft alleen een verzoek in data/handel/; DEZE engine voert uit met de vaste
        controles: alleen een demo-account, lot 0,01 t/m max_lot, stop-loss verplicht, verzoek hooguit 20 s oud,
        markt open. Posities krijgen magic 0 (= handmatig): de bot past ze nooit aan."""
        cfg = self.cfg.get("dashboard_handel", {})
        if not cfg.get("enabled", True) or not self.stop_file:
            return
        d = self.stop_file.parent / "handel"
        if not d.exists():
            return
        for f in sorted(d.glob("verzoek_*.json"))[:5]:
            rid = f.stem.split("_", 1)[1]
            try:
                req = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                req = {}
            f.unlink(missing_ok=True)
            res = self._dash_order_one(req, now, tick, cfg)
            res["id"] = rid
            (d / f"resultaat_{rid}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
            self.db.event("INFO" if res.get("ok") else "WARNING", "DASH_ORDER",
                          f"{req.get('soort')} {req.get('side', '')} {req.get('lot', '')} ticket {req.get('ticket', '')}: "
                          f"{res.get('detail')}")
            if res.get("ok"):
                self.tg.send(f"{M.HEADER}\n\n🖐 Handmatig via dashboard: {res.get('detail')}")
        for f in d.glob("resultaat_*.json"):          # oude resultaten opruimen
            try:
                if time.time() - f.stat().st_mtime > 600:
                    f.unlink()
            except OSError:
                pass

    def _dash_order_one(self, req: dict, now, tick, cfg: dict) -> dict:
        try:
            age = (now - parse_iso(req.get("ts_utc"))).total_seconds()
        except Exception:
            age = 1e9
        if age > float(cfg.get("max_leeftijd_s", 20)):
            return {"ok": False, "detail": "verzoek te oud (niet uitgevoerd)"}
        if not self.is_demo:
            return {"ok": False, "detail": "alleen op een demo-account (live is geblokkeerd)"}
        if req.get("soort") == "sluit":
            try:
                ticket = int(req.get("ticket"))
            except (TypeError, ValueError):
                return {"ok": False, "detail": "ongeldig ticket"}
            allp = list(self.broker.positions(self.magic)) + list(self.broker.manual_positions(self.magic))
            pos = next((p for p in allp if p.ticket == ticket), None)
            if pos is None:
                return {"ok": False, "detail": f"positie {ticket} niet (meer) open"}
            r = self.broker.close_position(pos, "CGB-HAND-sluit")
            if not r.ok:
                return {"ok": False, "detail": f"sluiten mislukt: {r.status} {r.retcode} {r.message}"}
            return {"ok": True, "ticket": ticket, "prijs": r.price,
                    "detail": f"positie {ticket} {pos.side} {pos.volume} gesloten @ {r.price}"}
        if req.get("soort") != "open":
            return {"ok": False, "detail": "onbekend verzoek"}
        side = req.get("side")
        if side not in (BUY, SELL):
            return {"ok": False, "detail": "richting moet BUY of SELL zijn"}
        if self.status != market.OPEN or tick is None:
            return {"ok": False, "detail": f"markt niet open ({self.status})"}
        try:
            lot = round(float(req.get("lot")), 2)
            sl_usd = float(req.get("sl_usd"))
            tp_usd = float(req.get("tp_usd") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "detail": "ongeldige invoer"}
        max_lot = float(cfg.get("max_lot", 0.10))
        if not 0.01 <= lot <= max_lot:
            return {"ok": False, "detail": f"lot moet tussen 0,01 en {max_lot:.2f} liggen"}
        if not 1 <= sl_usd <= 100 or not (tp_usd == 0 or 1 <= tp_usd <= 300):
            return {"ok": False, "detail": "stop-loss 1–100 USD afstand verplicht; take-profit 0 of 1–300 USD"}
        px = tick.ask if side == BUY else tick.bid
        sg = 1 if side == BUY else -1
        sl = round(px - sg * sl_usd, 2)
        tp = round(px + sg * tp_usd, 2) if tp_usd else 0.0
        ok, why = self.broker.check_margin(side, lot) if hasattr(self.broker, "check_margin") else (True, "")
        if not ok:
            return {"ok": False, "detail": why}
        r = self.broker.market_order(side, lot, sl, tp, 0, "CGB-HAND-dash")
        if not r.ok:
            return {"ok": False, "detail": f"order niet uitgevoerd: {r.status} {r.retcode} {r.message}"}
        return {"ok": True, "ticket": r.position or r.ticket, "prijs": r.price,
                "detail": f"{side} {lot} @ {r.price} · SL {sl:.2f}" + (f" · TP {tp:.2f}" if tp else " · geen TP")}

    def send_test_buttons(self) -> str:
        """Testbericht met knoppen. Een tik plaatst NOOIT een order (aparte callback 'tx'/'ts')."""
        pid = uuid.uuid4().hex[:8]
        tick = self.broker.tick() if self.broker.is_connected() else None
        price = tick.ask if tick else 3650.00
        sig = Signal(BUY, "testbericht — controle van de knoppen", None, price, round(price - 15, 2), round(price + 30, 2))
        expiry = utc_now() + timedelta(seconds=int(self.cfg.get("telegram_buttons", {}).get("expiry_seconds", 300)))
        text = M.button_signal_msg(sig, self.symbol, price, sig.sl, sig.tp, 0.01, 0.25, expiry, test=True)
        mid = self.tg.send_buttons(text, M.button_rows(BUY, 0.01, pid, test=True))
        self.db.set("btn_test", {"id": pid, "msg_id": mid})
        self.db.event("INFO", "BTN_TEST", f"testbericht {pid} (msg {mid})")
        return "Testbericht met knoppen verstuurd." if mid else "Testbericht verstuurd zonder knoppen (Telegram-fout)."

    def _handle_callback(self, data: str, cb_id, msg_id) -> None:
        kind, _, pid = (data or "").partition(":")
        if kind == "am":
            self._auto_callback(pid, cb_id, msg_id)
            return
        if kind == "al":
            self.tg.answer_callback(cb_id, "Komt eraan.")
            if pid == "chart":
                png, cap = self.chart("/grafiek M15")
                self.tg.send_photo(png, cap) if png else self.tg.send(cap)
            elif pid == "leren":
                self.tg.send(self.learner.command("/leren") if self.learner else "Leerlus staat uit.")
            elif pid == "health":
                self.tg.send(self.health(utc_now()))
            return
        if kind == "bs":
            self.tg.remove_buttons(msg_id)
            if pid == "off2":
                self.db.event("INFO", "STOP_VERZOEK", "via Telegram")
                self.tg.answer_callback(cb_id, "Bot gaat uit.")
                self.tg.send(f"{M.HEADER}\n\n⏻ Bot gaat UIT (via Telegram). Open posities houden hun SL/TP bij de broker.\n"
                             "Weer aanzetten: stuur /botaan — de waakhond op de pc start hem binnen ±1 minuut.")
                if getattr(self.tg, "outbox", None):
                    self.tg.flush()
                if self.stop_file:
                    self.stop_file.touch()
                else:
                    self.running = False
            else:
                self.tg.answer_callback(cb_id, "Geannuleerd, bot blijft aan.")
            return
        if kind in ("tx", "ts"):
            t = self.db.get("btn_test") or {}
            self.tg.remove_buttons(msg_id)
            if t.get("id") != pid:
                self.tg.answer_callback(cb_id, "Oude testknop.")
                return
            self.db.set("btn_test", {})
            what = "KOPEN" if kind == "tx" else "Overslaan"
            self.db.event("INFO", "BTN_TEST_OK", f"{what} {pid}")
            self.tg.answer_callback(cb_id, f"✅ Test geslaagd: '{what}' ontvangen. Geen order geplaatst.")
            self.tg.send(f"{M.HEADER}\n\n🧪 Knoptest geslaagd: de bot ontving '{what}' van jouw account. "
                         "Er is GEEN order geplaatst.")
            return
        p = self.db.get("btn_pending")
        if not p or p.get("id") != pid:
            self.tg.answer_callback(cb_id, "Dit signaal is niet meer actief.")
            self.tg.remove_buttons(msg_id)
            return
        if p.get("used"):
            self.tg.answer_callback(cb_id, "Al afgehandeld.")
            return
        p["used"] = True
        self.db.set("btn_pending", p)
        self.tg.remove_buttons(p.get("msg_id") or msg_id)
        if kind == "s":
            self.db.event("INFO", "BTN_SKIP", f"{p['action']} {pid}")
            self.tg.answer_callback(cb_id, "Overgeslagen.")
            self.tg.send(f"{M.HEADER}\n\n❌ Signaal overgeslagen ({p['action']}). Geen order.")
            return
        ok, why = self._confirm_order(p)
        self.tg.answer_callback(cb_id, "Order verstuurd." if ok else f"Geweigerd: {why}"[:190])
        if not ok:
            self.db.event("INFO", "BTN_REFUSED", f"{pid}: {why}")
            self.tg.send(M.alert("KNOP-ORDER GEWEIGERD", why))

    def _confirm_order(self, p: dict) -> tuple[bool, str]:
        """Alle veiligheidscontroles opnieuw op het moment van de tik. Geeft (ok, reden) terug."""
        now = utc_now()
        cfgb = self.cfg.get("telegram_buttons", {})
        age = (now - parse_iso(p["created"])).total_seconds()
        if age > cfgb.get("expiry_seconds", 300):
            return False, f"knop verlopen ({age / 60:.0f} min oud)"
        if self.mode != "SIGNAL_ONLY" or not self._buttons_on():
            return False, "knoppen niet actief in deze modus / geen demo-account"
        if not self.broker.is_connected():
            return False, "geen MT5-verbinding"
        if self.broker.algo_trading_allowed() is False:
            return False, "de knop 'Algo Trading' staat UIT in MT5 — zet hem aan en tik opnieuw (binnen de geldigheid)"
        acc = self.broker.account()
        if acc is None or not acc.is_demo:
            return False, "geen demo-account (live is geblokkeerd)"
        if self.news:
            ev = self.news.blackout(now)
            if ev:
                return False, f"nieuws-blackout: {ev.title}"
        tick = self.broker.tick()
        if not tick:
            return False, "geen actuele koers"
        positions = self.broker.positions(self.magic)
        ctx = self._risk_ctx(acc, positions, tick, self.status, now)
        decision = self.risk.check_new_trade(ctx)
        if not decision.allowed:
            return False, "; ".join(decision.reasons)
        sig = Signal(p["action"], p["reason"], parse_iso(p["candle"]) if p.get("candle") else None,
                     p["entry_ref"], p["sl"], p["tp"])
        price = tick.ask if sig.action == BUY else tick.bid
        sl_dist = abs(sig.entry_ref - sig.sl)
        adverse = (price - p["price"]) if sig.action == BUY else (p["price"] - price)
        if sl_dist <= 0 or adverse > cfgb.get("max_drift_r", 0.25) * sl_dist:
            return False, f"prijs is te ver weggelopen ({adverse:+.2f} t.o.v. het signaal)"
        sl, tp = self._levels(sig, price)
        vol, risk_money, why = self.risk.position_size(acc.equity, price, sl, self.spec)
        if vol is None:
            return False, why
        sig.meta["bron"] = "Telegram-knop"
        ok = self._execute(sig, vol, sl, tp, risk_money / acc.equity * 100, "KNOP")
        return ok, "" if ok else "order niet uitgevoerd (zie melding/log)"

    def _levels(self, sig: Signal, price: float) -> tuple[float, float]:
        """Behoud de SL/TP-afstanden van het signaal, maar ten opzichte van de werkelijke prijs."""
        d = self.spec.digits
        if sig.meta.get("sl_vast") and sig.sl:     # TL: stop is een vaste koers (onder candle/trendlijn), doel = rr × risico
            rr = float(sig.meta.get("rr", 3.0))
            if sig.action == BUY:
                return round(sig.sl, d), round(price + rr * (price - sig.sl), d)
            return round(sig.sl, d), round(price - rr * (sig.sl - price), d)
        sl_dist, tp_dist = abs(sig.entry_ref - sig.sl), abs(sig.tp - sig.entry_ref)
        if sig.action == BUY:
            return round(price - sl_dist, d), round(price + tp_dist, d)
        return round(price + sl_dist, d), round(price - tp_dist, d)

    # ------------------------------------------------------------------ Telegram
    def _process_commands(self) -> None:
        while not self.tg.commands.empty():
            item = self.tg.commands.get()
            if isinstance(item, tuple) and item and item[0] == "CB":
                try:
                    self._handle_callback(*item[1:])
                except Exception as e:
                    log.exception("Knop verwerken mislukt")
                    self.tg.send(M.alert("KNOP-FOUT", repr(e)))
                continue
            cmd = item.split()[0].split("@")[0].lower()
            try:
                if cmd == "/grafiek":
                    png, caption = self.chart(item)
                    if png:
                        self.tg.send_photo(png, caption)
                    else:
                        self.tg.send(caption)
                    continue
                if cmd in ("/trade", "/dagboek"):
                    self.tg.send(self.journal(cmd, item))
                    continue
                if cmd in ("/alles", "/overzicht"):
                    btn = [("📊 Grafiek", "al:chart"), ("⏹ Auto UIT" if self.mode == "AUTO_DEMO" else "▶️ Auto AAN",
                                                       "am:off" if self.mode == "AUTO_DEMO" else "am:on")]
                    self.tg.send_buttons(self.overview(), [btn, [("🧠 Leren", "al:leren"), ("🩺 Gezondheid", "al:health")]])
                    continue
                if cmd == "/botuit":
                    self.tg.send_buttons(f"{M.HEADER}\n\nDe hele bot UITZETTEN? Er worden dan geen signalen, trades of "
                                         "meldingen meer gedaan tot je /botaan stuurt.",
                                         [[("⏻ Ja, bot UIT", "bs:off2"), ("Annuleren", "bs:x")]])
                    continue
                if cmd == "/botaan":
                    self.tg.send("De bot staat al aan.")
                    continue
                if cmd == "/auto":
                    self.auto_panel()
                    continue
                if cmd == "/ai":
                    self.tg.send(self.ai.command(item) if self.ai else "AI-trader niet beschikbaar in deze strategie.")
                    continue
                if cmd == "/bewijs":
                    from core import evidence
                    from core.config import ROOT
                    hub = ROOT / "data" / "hub.sqlite" if self.cfg.get("hub", {}).get("enabled") else None
                    self.tg.send(evidence.report(self.db.conn, hub))
                    continue
                if cmd == "/publiceer":
                    self.tg.send(self.publish(item))
                    continue
                if cmd == "/deelnemen":
                    self.tg.send(self.telemetry.command(item))
                    continue
                if cmd == "/handmatig":
                    self.tg.send(self.manual.report())
                    continue
                if cmd == "/regime":
                    self.tg.send(self.rlearner.status_text() if self.rlearner else "Regimebewaking staat uit.")
                    continue
                if cmd == "/leren":
                    self.tg.send(self.learner.command(item) if self.learner else
                                 "Leerlus staat uit (alleen bij strategie WEEKEND_G1_W3_V1).")
                    continue
                self.tg.send(self.handle_command(cmd))
            except Exception as e:
                log.exception("Commando %s mislukt", cmd)
                self.tg.send(f"Commando {cmd} mislukt: {e}")

    def _send_chart_quiet(self, caption: str) -> None:
        """Stuurt een M15-grafiek (posities + signalen) mee met een bericht. Mag nooit iets blokkeren."""
        if not self.cfg.get("telegram_charts", {}).get("enabled", True):
            return
        try:
            png, _ = self.chart("/grafiek M15")
            if png:
                self.tg.send_photo(png, caption)
        except Exception as e:
            log.warning("Grafiek bij bericht mislukt: %s", e)

    def auto_panel(self) -> None:
        """/auto: toont de stand van automatische (demo)handel met een AAN/UIT-knop."""
        on = self.mode == "AUTO_DEMO"
        txt = (f"{M.HEADER}\n\nAutomatische handel: {'AAN' if on else 'UIT'} (modus {self.mode})\n"
               f"Strategie: {self.strategy.name} · alleen demo · risico {self.risk.cfg['risk_per_trade_pct']}% per trade")
        if self.config_mode != "AUTO_DEMO":
            self.tg.send(txt + "\nAanzetten kan niet: config staat niet op AUTO_DEMO.")
            return
        btn = [("⏹ Automatisch UIT", "am:off")] if on else [("▶️ Automatisch AAN", "am:on")]
        self.tg.send_buttons(txt, [btn])

    def _auto_callback(self, kind: str, cb_id, msg_id) -> None:
        self.tg.remove_buttons(msg_id)
        if kind == "off":
            self.db.set("mode_override", "SIGNAL_ONLY")
            self.db.event("INFO", "AUTO_UIT", "via Telegram-knop")
            self.tg.answer_callback(cb_id, "Automatische handel UIT.")
            self.tg.send(f"{M.HEADER}\n\n⏹ Automatische handel UIT. Modus nu {self.mode}. Open posities houden hun SL/TP.")
            return
        if kind == "on":
            self.tg.answer_callback(cb_id, "Bevestig hieronder.")
            self.tg.send_buttons(f"{M.HEADER}\n\nAutomatische DEMO-handel aanzetten? ({self.strategy.name}, "
                                 f"{self.risk.cfg['risk_per_trade_pct']}% risico per trade)",
                                 [[("✅ Ja, AAN", "am:on2"), ("Annuleren", "am:x")]])
            return
        if kind == "x":
            self.tg.answer_callback(cb_id, "Geannuleerd.")
            return
        if kind == "on2":
            if not self.is_demo or self.config_mode != "AUTO_DEMO":
                self.tg.answer_callback(cb_id, "Niet toegestaan: alleen op demo met config AUTO_DEMO.")
                return
            if self.safety_stop:
                self.tg.answer_callback(cb_id, "Veiligheidsstop actief: eerst handmatig resetten.")
                return
            self.db.set("mode_override", None)
            self.db.event("INFO", "AUTO_AAN", "via Telegram-knop")
            self.tg.answer_callback(cb_id, "Automatische handel AAN.")
            self.tg.send(f"{M.HEADER}\n\n▶️ Automatische DEMO-handel AAN. Modus nu {self.mode}.")

    def chart(self, text: str) -> tuple[bytes | None, str]:
        """'/grafiek [M5|M15|H1|H4]': candles + open posities (instap/SL/TP) + signalen als PNG. Alleen lezen."""
        from telegram.chart_png import render, UP, DN, WHITE
        parts = text.split()
        tf = parts[1].upper() if len(parts) > 1 and parts[1].upper() in ("M5", "M15", "H1", "H4") else "M15"
        if not self.broker.is_connected():
            return None, "Grafiek niet beschikbaar: geen verbinding met MT5."
        try:
            cs = self.broker.candles(tf, 96)
        except Exception as e:
            return None, f"Grafiek nu niet beschikbaar ({type(e).__name__}): de serverklok wordt nog geverifieerd — dat lukt zodra de markt koersen geeft."
        if not cs:
            return None, f"Grafiek niet beschikbaar: geen {tf}-candles."
        levels, lines = [], []
        for p in self.broker.positions(self.magic):
            levels += [(p.price_open, WHITE, False), (p.sl, DN, True), (p.tp, UP, True)]
            lines.append(f"{p.side} {p.volume} @ {p.price_open:.2f} SL {p.sl:.2f} TP {p.tp:.2f} ({p.profit:+.2f})")
        markers, start = [], iso(cs[0].open_utc)
        rows = self.db.conn.execute("SELECT ts_utc, action, entry_ref FROM signals WHERE action IN ('BUY', 'SELL') "
                                    "AND entry_ref IS NOT NULL AND ts_utc >= ? "
                                    "ORDER BY ts_utc", (start,)).fetchall()
        for ts, action, entry in rows:
            idx = max([i for i, c in enumerate(cs) if iso(c.open_utc) <= ts] or [0])
            markers.append((idx, entry, UP if action == "BUY" else DN, action == "BUY"))
            lines.append(f"Signaal {action} {entry:.2f} om {fmt_nl(parse_iso(ts))[11:16]} NL")
        last = cs[-1]
        caption = (f"XAUUSD {tf} · laatste {last.close:.2f} · {len(cs)} candles t/m {fmt_nl(last.open_utc)[:16]} NL\n"
                   + ("\n".join(lines) if lines else "Geen open botposities of signalen in beeld.")
                   + "\nWit = instap, rood/groen gestreept = SL/TP, goud = laatste koers. Alleen lezen.")
        return render(cs, levels, markers), caption

    def journal(self, cmd: str, text: str) -> str:
        """Tradedagboek eigenaar: '/trade <reden>' bewaart één regel; '/dagboek' toont de laatste 10."""
        self.db.conn.execute("CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, ts_utc TEXT, text TEXT)")
        if cmd == "/dagboek" and len(text.split(None, 1)) > 1:
            cmd = "/trade"                     # '/dagboek <reden>' = notitie, '/dagboek' alleen = tonen
        if cmd == "/trade":
            note = text.split(None, 1)[1].strip() if len(text.split(None, 1)) > 1 else ""
            if not note:
                return "Gebruik: /trade <waarom je instapt>, bijv. /trade koop na dip onder H4-low, SL 30 TP 30"
            t = self.broker.tick() if self.broker.is_connected() else None
            px = f" (bid {t.bid:.2f})" if t else ""
            self.db._x("INSERT INTO journal(ts_utc,text) VALUES(?,?)", (iso(utc_now()), note[:500] + px))
            return f"📝 Genoteerd in je tradedagboek{px}." + self.manual.attach_note(note, utc_now())
        rows = self.db.conn.execute("SELECT ts_utc,text FROM journal ORDER BY id DESC LIMIT 10").fetchall()
        if not rows:
            return "Je tradedagboek is nog leeg. Noteer met /trade <reden>."
        return "📝 TRADEDAGBOEK (laatste 10)\n\n" + "\n".join(f"{fmt_nl(parse_iso(ts))}: {tx}" for ts, tx in rows)

    def health(self, now) -> str:
        """Gezondheidsoverzicht: draaitijd, data, database, back-ups, schijfruimte, waakhond."""
        import shutil
        from core.config import ROOT
        lines = [M.HEADER, "", "🩺 GEZONDHEID"]
        try:
            st = self.db.conn.execute("SELECT ts_utc FROM events WHERE kind='START' ORDER BY id DESC LIMIT 1").fetchone()
            if st:
                up = now - parse_iso(st[0])
                lines.append(f"Draait sinds: {fmt_nl(parse_iso(st[0]))} ({up.days} d {up.seconds // 3600} u)")
        except Exception:
            pass
        t = self.broker.tick() if self.broker.is_connected() else None
        age = f"{(now - t.time_utc).total_seconds():.0f} s" if t and t.time_utc else "onbekend"
        lines.append(f"Markt: {self.status} | laatste koers {age} oud | MT5 {'verbonden' if self.broker.is_connected() else 'NIET verbonden'}")
        algo = self.broker.algo_trading_allowed()
        lines.append(f"Algo Trading in MT5: {'aan' if algo else 'UIT' if algo is False else 'onbekend'}")
        db_path = ROOT / "data" / "bot.sqlite"
        if db_path.exists():
            lines.append(f"Database: {db_path.stat().st_size / 1e6:.1f} MB")
        if self.backup_dir is not None and self.backup_dir.exists():
            bk = sorted(self.backup_dir.glob("bot_*.sqlite"))
            lines.append(f"Back-ups: {len(bk)} (laatste {bk[-1].stem[4:] if bk else '—'})")
        try:
            free = shutil.disk_usage(ROOT).free / 1e9
            lines.append(f"Vrije schijfruimte: {free:.1f} GB" + (" ⚠️ LAAG" if free < 2 else ""))
        except Exception:
            pass
        lines.append(f"Waakhond: {self._watchdog_line()}")
        lines.append(self.perf_line())
        try:
            jm = self.db.conn.execute("PRAGMA journal_mode").fetchone()[0]
            nh = self.db.conn.execute("SELECT COUNT(*) FROM signals WHERE action='HOLD'").fetchone()[0]
            lines.append(f"Database-modus: {jm.upper()} · HOLD-regels: {nh}")
        except Exception:
            pass
        if self.telemetry.enabled:
            last = self.db.get("deelnemen_laatst") or {}
            lines.append(f"Deelnemen: laatst verstuurd {last.get('tijd', '—')} ({last.get('aantal', 0)} regels)")
        lines.append(f"Tijd: {fmt_nl(now)}")
        return "\n".join(lines)

    def _watchdog_line(self) -> str:
        from core.config import ROOT
        st = ROOT / "data" / "watchdog_state.json"
        if not st.exists():
            return "niet geïnstalleerd"
        age = (time.time() - st.stat().st_mtime) / 60
        return "actief (elke minuut)" if age < 3 else f"⚠️ laatste controle {age:.0f} min geleden"

    @staticmethod
    def _next_ny(now, weekday: int, hh: int, mm: int) -> str:
        ny = now.astimezone(NY_TZ)
        d = ny.replace(hour=hh, minute=mm, second=0, microsecond=0) + timedelta(days=(weekday - ny.weekday()) % 7)
        if d <= ny:
            d += timedelta(days=7)
        return fmt_nl(d)[:16]

    def overview(self) -> str:
        """/alles: alle informatie in één bericht."""
        import shutil
        from core.config import ROOT
        now = utc_now()
        L = [f"{M.HEADER} — OVERZICHT {fmt_nl(now)[:16]}", ""]
        auto = self.mode == "AUTO_DEMO"
        L.append("🟢 BOT")
        L.append(f"Markt: {self.status} · MT5: {'verbonden' if self.broker.is_connected() else 'NIET verbonden'}")
        L.append(f"Modus: {self.mode} · automatisch handelen: {'AAN' if auto else 'UIT'}"
                 + (" · ⏸ gepauzeerd" if self.paused else "") + (" · ⛔ VEILIGHEIDSSTOP" if self.safety_stop else ""))
        L.append(f"Waakhond: {self._watchdog_line()}")
        t = self.broker.tick() if self.broker.is_connected() else None
        a = self.broker.account() if self.broker.is_connected() else None
        L += ["", "💰 ACCOUNT"]
        if t:
            L.append(f"Goud: bied {t.bid:.2f} / laat {t.ask:.2f} (spread {t.spread:.2f})")
        if a:
            L.append(f"Saldo {a.balance:.2f} {a.currency} · equity {a.equity:.2f} · {'DEMO' if self.is_demo else 'LIVE'}")
        ps = self.broker.positions(self.magic) if self.broker.is_connected() else []
        L += ["", "📈 POSITIES (bot)"]
        L += [f"{p.side} {p.volume} @ {p.price_open:.2f} · SL {p.sl:.2f} · TP {p.tp:.2f} · {p.profit:+.2f}" for p in ps] or ["Geen."]
        trades = self.db.trades()
        nets = [r[3] + r[4] + r[5] for r in trades]
        today = [r[3] + r[4] + r[5] for r in trades if r[6].startswith(now.date().isoformat())]
        L += ["", "📊 RESULTAAT", f"Vandaag: {len(today)} trades, {sum(today):+.2f} · totaal: {len(nets)} trades, {sum(nets):+.2f}"]
        L += ["", f"🎯 STRATEGIE {self.strategy.name}"]
        if getattr(self.strategy, "name", "") in ("WEEKEND_G1_W3_V1", "G1W3_PLUS_R_V1"):
            L.append(f"Volgende G1 (weekend long): {self._next_ny(now, 4, 14, 0)} NL")
            L.append(f"Volgende W3 (maandag short): {self._next_ny(now, 6, 18, 31)} NL")
        if hasattr(self.strategy, "evaluate_all"):
            rk = self.risk.cfg
            L.append(f"Poten: G1 · W3 · R (trendomslag H1){' · DAG (daghandel)' if self.dag else ''}{' · AIDAG (AI-daghandel)' if self.aidag else ''} · max {rk['max_open_positions']} posities · "
                     f"{rk['risk_per_trade_pct']}% per trade · lot {rk.get('min_volume_lots', 0.01)}–{rk.get('max_volume_lots', 0.12)}")
        if self.learner is not None:
            L.append(self.learner.summary_line())
        L.append(self.manual.summary_line())
        last = self.db.conn.execute("SELECT ts_utc, action, entry_ref FROM signals WHERE action IN ('BUY', 'SELL') "
                                    "AND entry_ref IS NOT NULL "
                                    "ORDER BY ts_utc DESC LIMIT 1").fetchone()
        if last:
            L.append(f"Laatste signaal: {last[1]} {last[2]:.2f} op {fmt_nl(parse_iso(last[0]))[:16]} NL")
        obs = [x.summary_line() for x in (self.s1, self.g1, self.wt) if x is not None]
        if obs:
            L += ["", "👁 OBSERVATIES (geen orders)"] + obs
        if self.news:
            try:
                sc, n = self.news.sentiment(now)
                L += ["", f"📰 NIEUWS: sentiment goud {sc:+.2f} ({n} koppen, 6 u)"]
            except Exception:
                pass
        hb = self.db.conn.execute("SELECT MAX(ts_utc) FROM events WHERE kind='HEARTBEAT'").fetchone()[0]
        st = self.db.conn.execute("SELECT MAX(ts_utc) FROM events WHERE kind='START'").fetchone()[0]
        L += ["", "🩺 GEZONDHEID",
              f"Draait sinds: {fmt_nl(parse_iso(st))[:16] if st else '—'} · laatste heartbeat: {fmt_nl(parse_iso(hb))[11:16] if hb else '—'}"]
        try:
            L.append(f"Vrije schijf: {shutil.disk_usage(ROOT).free / 1e9:.0f} GB")
        except Exception:
            pass
        L += ["", "Alle commando's: /help"]
        return "\n".join(L)

    def handle_command(self, cmd: str) -> str:
        now = utc_now()
        if cmd == "/help" or cmd == "/start":
            return M.HELP
        if cmd == "/status":
            return (f"{M.HEADER}\nStatus markt: {self.status}\nModus: {self.mode}\n"
                    f"Gepauzeerd: {'ja' if self.paused else 'nee'}\n"
                    f"Veiligheidsstop: {'JA' if self.safety_stop else 'nee'}\n"
                    f"MT5 verbonden: {'ja' if self.broker.is_connected() else 'NEE'}\n"
                    f"Klok geverifieerd: {'ja' if self.broker.clock_verified else 'nee'}\n"
                    f"Knoppen in signalen: {'aan (demo)' if self._buttons_on() else 'uit'}"
                    f"{' — ⚠️ Algo Trading staat UIT in MT5' if self._buttons_on() and self.broker.algo_trading_allowed() is False else ''}\n"
                    f"S1-observatie: {'aan' if self.s1 else 'uit'} | G1-weekend: {'aan' if self.g1 else 'uit'} | "
                    f"BTC-meldingen: {'aan' if self.btc else 'uit'}\n"
                    f"Tijd: {fmt_nl(now)}")
        if cmd == "/price":
            t = self.broker.tick()
            if not t:
                return "Geen prijs beschikbaar."
            when = fmt_nl(t.time_utc) if t.time_utc else "tijd ongeverifieerd"
            return f"{self.symbol}\nBid {t.bid:.2f}  Ask {t.ask:.2f}\nSpread {t.spread:.2f}\nTick: {when}"
        if cmd == "/balance":
            a = self.broker.account()
            return (f"Saldo: {a.balance:.2f} {a.currency}\nEquity: {a.equity:.2f}\nVrije marge: {a.margin_free:.2f}"
                    if a else "Accountinfo niet beschikbaar.")
        if cmd == "/positions":
            ps = self.broker.positions(self.magic)
            if not ps:
                return "Geen open botposities."
            return "\n\n".join(f"#{p.ticket} {p.side} {p.volume}\nOpen {p.price_open:.2f} SL {p.sl:.2f} TP {p.tp:.2f}\n"
                               f"Resultaat {p.profit:+.2f}" for p in ps)
        if cmd == "/performance":
            nets = [r[3] + r[4] + r[5] for r in self.db.trades()]
            return format_summary(summarize(nets), f"Resultaten ({'DEMO' if self.is_demo else 'LIVE'})")
        if cmd == "/report":
            day = now.date().isoformat()
            nets = [r[3] + r[4] + r[5] for r in self.db.trades() if r[6].startswith(day)]
            return format_summary(summarize(nets), f"Dagrapport {day} (UTC-dag)")
        if cmd == "/testknop":
            return self.send_test_buttons()
        if cmd == "/btc":
            return self.btc.report(now) if self.btc else "BTC-meldingen staan uit."
        if cmd == "/health":
            return self.health(now)
        if cmd == "/g1":
            return self.g1.report() if self.g1 else "G1-weekendobservatie staat uit."
        if cmd in ("/k4", "/doel"):
            return self.k4.report(now) if self.k4 else "Kantoor 4 staat uit."
        if cmd == "/wt":
            return self.wt.report() if self.wt else "Weektrend-meting staat uit."
        if cmd == "/tl":
            if not self.tl:
                return "Trendlijn-koop (TL) staat uit (trendlijn.enabled)."
            w = self.db.get("tl_wachtend", []) or []
            return ("CLAUDE GOLD BOT — TL · trendlijn-koop v2 (ONBEWEZEN, alleen demo)\n"
                    "H1: stijgende bodems + trendlijn + supportgebied, afwijzingscandle → koopstop 0,1×ATR boven die candle "
                    "(3 u geldig), stop onder candle/trendlijn, doel 3R, uit na 48 u, alleen kopen.\n"
                    + ("Wachtende koopstops:\n" + "\n".join(f"• koop boven {x['koopstop']} · stop {x['stop']} · geldig tot "
                                                           f"{fmt_nl(parse_iso(x['geldig_tot']))[:16]}" for x in w)
                       if w else "Geen wachtende koopstop."))
        if cmd == "/k2":                     # kantoor 2-tak (eigen proces tools/kantoor2_bewaker.py), alleen lezen hier
            from core import kantoor2 as _k2
            try:
                st = json.loads((self.stop_file.parent / "k2" / "status.json").read_text(encoding="utf-8"))
            except Exception:
                st = None
            return _k2.status_tekst(st, now)
        if cmd == "/k2_reset":
            (self.stop_file.parent / "k2").mkdir(parents=True, exist_ok=True)
            (self.stop_file.parent / "k2" / "RESET_STOP").write_text(iso(now), encoding="utf-8")
            return "K2: verzoek om de veiligheidsstop op te heffen is doorgegeven aan de K2-tak (bevestiging volgt)."
        if cmd == "/dag":
            return self.dag.status_text(now) if self.dag else "Daghandel (DAG) staat uit (daghandel.enabled)."
        if cmd == "/dag_vrijgeven":
            return self.dag.unblock("eigenaar via Telegram") if self.dag else "Daghandel (DAG) staat uit."
        if cmd == "/aidag":
            return (self.aidag.status_text(now) if self.aidag else
                    "AI-daghandel (AIDAG) staat uit (ai_daghandel.enabled, en de AI-trader moet bestaan).")
        if cmd == "/aidag_vrijgeven":
            return self.aidag.unblock("eigenaar via Telegram") if self.aidag else "AI-daghandel (AIDAG) staat uit."
        if cmd == "/s1":
            return self.s1.report() if self.s1 else "S1-observatie staat uit."
        if cmd == "/week":
            return self.week_report(now)
        if cmd == "/news":
            if not self.news:
                return "Nieuwsfeed staat uit."
            t = self.broker.tick()
            return M.news_briefing(self.news, now, t.bid if t else None, "NIEUWS NU")
        if cmd == "/strategy":
            return f"Actieve strategie: {self.strategy.name}\nZie README voor de regels."
        if cmd == "/mode":
            return f"Modus: {self.mode} (config: {self.config_mode})\nAUTO_LIVE: geblokkeerd in v1.0"
        if cmd == "/pause":
            self.paused = True
            self.db.set("paused", True)
            return "Nieuwe trades GEBLOKKEERD. Open posities blijven beschermd door SL/TP."
        if cmd == "/resume":
            if self.safety_stop:
                return "Veiligheidsstop actief: hervatten vereist handmatige reset (tools/reset_safety.py)."
            self.paused = False
            self.db.set("paused", False)
            return f"Hervat. Modus: {self.mode}. Alle risicocontroles blijven actief."
        if cmd == "/stop":
            self.stop_confirm_until = now + timedelta(seconds=60)
            return "Automatische handel uitschakelen? Stuur /confirm binnen 60 seconden."
        if cmd == "/confirm":
            if self.stop_confirm_until and now <= self.stop_confirm_until:
                self.stop_confirm_until = None
                self.db.set("mode_override", "SIGNAL_ONLY")
                return "Automatische handel UITGESCHAKELD. Modus nu SIGNAL_ONLY (blijft zo na herstart)."
            return "Niets te bevestigen."
        return "Onbekend commando. /help voor het overzicht."
