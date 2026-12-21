"""KANTOOR 2 — draaiende tak van de engine (bewaker). Eigen proces, want één Python-proces kan maar aan één
MetaTrader-terminal tegelijk koppelen: de hoofd-engine blijft op Pepperstone (kantoor 1), deze tak koppelt ALLEEN aan
C:\\MT5-ReadOnly\\terminal64.exe (FTMO, pad wordt gecontroleerd). Elke ~10 s: momentopname voor het dashboard
(data/k2/snapshot.json), bewakingsronde (core/kantoor2.K2Tak), status voor /k2 (data/k2/status.json), hartslag.
Opent NOOIT trades. Sluit alleen posities bij een K2-veiligheidsstop als 'kantoor2.sluit_posities_bij_stop' aan staat.
Start/herstart: de waakhond (tools/watchdog.py → ensure_k2_bewaker). Eén exemplaar tegelijk (data/k2/bewaker.lock)."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
K2 = ROOT / "data" / "k2"
TERMINAL = Path(r"C:\MT5-ReadOnly\terminal64.exe")


def log(msg: str) -> None:
    K2.mkdir(parents=True, exist_ok=True)
    with open(K2 / "bewaker.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now(timezone.utc).isoformat()} {msg}\n")


def schrijf(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def h4_bars(mt5, sym: str) -> list[dict]:
    from core.timeutil import iso, server_epoch_to_utc_ny_close
    rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_H4, 0, 60)
    out = []
    for r in rates if rates is not None else []:
        try:
            u = iso(server_epoch_to_utc_ny_close(float(r["time"])))
        except ValueError:
            u = None
        out.append({"time": int(r["time"]), "utc": u, "open": float(r["open"]), "high": float(r["high"]),
                    "low": float(r["low"]), "close": float(r["close"])})
    return out


def sluit_alles(mt5) -> list[str]:
    """Alleen bij een K2-veiligheidsstop met sluit_posities_bij_stop = aan, en alleen op een demo-account."""
    a = mt5.account_info()
    if a is None or a.trade_mode != 0:
        return ["niet gesloten: geen demo-account"]
    uit = []
    for p in mt5.positions_get() or []:
        t = mt5.symbol_info_tick(p.symbol)
        for fill in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN):
            r = mt5.order_send({"action": mt5.TRADE_ACTION_DEAL, "symbol": p.symbol, "volume": p.volume,
                                "type": mt5.ORDER_TYPE_SELL if p.type == 0 else mt5.ORDER_TYPE_BUY, "position": p.ticket,
                                "price": t.bid if p.type == 0 else t.ask, "deviation": 30, "magic": 0,
                                "comment": "CGB-K2-veiligheidsstop", "type_time": mt5.ORDER_TIME_GTC, "type_filling": fill})
            if r is not None and r.retcode != 10030:
                break
        uit.append(f"{p.ticket}: {'gesloten' if r is not None and r.retcode == mt5.TRADE_RETCODE_DONE else 'MISLUKT'}")
    return uit


def main() -> int:
    from core.config import load_config
    from core.kantoor2 import K2Tak
    from core.lock import SingleInstance
    from core.timeutil import utc_now
    from telegram.client import TelegramClient
    from tools import kantoor2_monitor

    lock = SingleInstance(K2 / "bewaker.lock")
    if not lock.acquire():
        return 0
    cfg = load_config()
    kcfg = cfg.get("kantoor2", {})
    if not kcfg.get("enabled", True):
        log("kantoor2.enabled = false → stop")
        return 0
    s = cfg["secrets"]
    tg = TelegramClient(s.get("TELEGRAM_TOKEN", ""), str(s.get("TELEGRAM_CHAT_ID", "")),
                        str(s.get("TELEGRAM_USER_ID", "") or s.get("TELEGRAM_CHAT_ID", "")))
    tak = K2Tak(K2, kcfg)
    import MetaTrader5 as mt5
    verbonden, sym, interval = False, "XAUUSD", float(kcfg.get("interval_s", 10))
    log("bewaker gestart")
    bron = [ROOT / "core" / "kantoor2.py", Path(__file__), ROOT / "tools" / "kantoor2_monitor.py"]
    mt0 = [f.stat().st_mtime for f in bron]
    while True:
        if [f.stat().st_mtime for f in bron] != mt0:          # code bijgewerkt → stoppen; waakhond start de nieuwe
            log("code bijgewerkt → herstart via waakhond")
            try:
                mt5.shutdown()
            except Exception:
                pass
            return 0
        now = utc_now()
        (K2 / "bewaker_alive").write_text(now.isoformat(), encoding="utf-8")
        if (K2 / "RESET_STOP").exists():
            (K2 / "RESET_STOP").unlink(missing_ok=True)
            tg.send(f"{tak.reset_stop('eigenaar via Telegram /k2_reset')}")
        try:
            if not verbonden:
                if not mt5.initialize(path=str(TERMINAL), timeout=20000):
                    raise RuntimeError(f"FTMO-terminal niet bereikbaar: {mt5.last_error()}")
                ti = mt5.terminal_info()
                if ti is None or Path(ti.path).resolve() != TERMINAL.parent.resolve():
                    mt5.shutdown()
                    raise RuntimeError(f"verkeerde terminal ({ti.path if ti else '?'}) — niets gelezen")
                verbonden = True
                if not (mt5.symbol_select(sym, True) and mt5.symbol_info(sym)):
                    sym = next((x.name for x in (mt5.symbols_get("*XAUUSD*") or [])), sym)
                log(f"gekoppeld aan FTMO ({ti.path}), symbool {sym}")
            snap = kantoor2_monitor.lees(mt5, mt5.terminal_info(), None, now)
            schrijf(K2 / "snapshot.json", snap)
            res = tak.stap(snap, h4_bars(mt5, sym), now)
            for m in res["berichten"]:
                tg.send(m)
            if res["sluit_alles"]:
                tg.send("🏢 K2 · veiligheidsstop — sluiten: " + ", ".join(sluit_alles(mt5) or ["geen posities"]))
            schrijf(K2 / "status.json", res["status"])
        except Exception as e:
            log(f"fout: {e!r}")
            schrijf(K2 / "status.json", {**tak.status({"verbonden": False, "fout": str(e)[:200]}, now)})
            if verbonden:
                try:
                    mt5.shutdown()
                except Exception:
                    pass
            verbonden = False
            time.sleep(20)
        tg.flush() if hasattr(tg, "flush") else None
        time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
