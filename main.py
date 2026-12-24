"""CLAUDE GOLD BOT V1.0 — startpunt.

Gebruik:  python main.py            (modus uit config/settings.json)
          python main.py --sim      (droogtest zonder MT5, alleen voor ontwikkeling)
"""
from __future__ import annotations

import argparse
import signal
import sys

from core.config import ROOT, load_config
from core.engine import Engine
from core.lock import SingleInstance
from core.logger import setup_logging
from data.db import Database
from risk.risk_manager import RiskManager
from strategy.factory import make_strategy
from telegram.client import TelegramClient


def build(cfg: dict, sim: bool = False) -> Engine:
    s = cfg["secrets"]
    if sim:
        from mt5.sim_adapter import SimBroker
        broker = SimBroker()
    else:
        from mt5.mt5_adapter import MT5Adapter
        broker = MT5Adapter(s, cfg["broker"], cfg["data"]["clock_samples_required"])
    db = Database(ROOT / "data" / ("sim.sqlite" if sim else "bot.sqlite"))
    tg = TelegramClient(s.get("TELEGRAM_TOKEN", ""), s.get("TELEGRAM_CHAT_ID", ""),
                        s.get("TELEGRAM_USER_ID", ""))
    engine = Engine(cfg, broker, db, tg, make_strategy(cfg["strategy"]), RiskManager(cfg["risk"]))
    engine.stop_file = ROOT / "data" / "STOP"
    engine.backup_dir = ROOT / "data" / "backups"
    if cfg.get("news", {}).get("enabled"):
        from news.feed import NewsService
        engine.news = NewsService(cfg["news"])
    if cfg.get("kantoor4", {}).get("enabled") and not sim:
        try:   # kantoor 4: papieren oefenkantoor met eigen database; mag de start van de bot nooit hinderen
            from core.kantoor4 import Kantoor4
            engine.k4 = Kantoor4(Database(ROOT / "data" / "k4" / "k4.sqlite"), db, tg, cfg["kantoor4"])
        except Exception as e:  # noqa: BLE001
            db.event("WARNING", "K4_ERROR", f"start: {e!r}")
    b = cfg.get("btc_signals", {})
    if b.get("enabled"):
        from crypto.btc_advisor import BtcAdvisor, BtcFeed
        engine.btc = BtcAdvisor(db, tg, BtcFeed(b.get("market", "BTC-EUR"), b.get("refresh_seconds", 300)),
                                b.get("market", "BTC-EUR"), b.get("daily_overview_nl", "08:00"))
    return engine


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true")
    args = ap.parse_args()
    log = setup_logging(ROOT / "logs")
    lock = SingleInstance(ROOT / "data" / "bot.lock")
    if not lock.acquire():
        log.error("De bot draait al (lockbestand bezet). Tweede proces gestopt.")
        return 1
    cfg = load_config()
    engine = build(cfg, args.sim)
    signal.signal(signal.SIGINT, lambda *_: setattr(engine, "running", False))
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, lambda *_: setattr(engine, "running", False))
    try:
        if not engine.startup():
            return 2
        log.info("Gestart in modus %s", engine.mode)
        engine.run()
    finally:
        engine.shutdown("handmatig gestopt" if not engine.running else "afsluiten")
        lock.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
