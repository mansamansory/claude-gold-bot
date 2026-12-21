"""KANTOOR 2 — meekijker (ALLEEN LEZEN) op de FTMO-terminal. Eén momentopname per run (waakhond: elke minuut).
Plaatst nooit orders, wijzigt niets. Koppelt alleen aan C:\\MT5-ReadOnly\\terminal64.exe (FTMO) en controleert dat;
de Pepperstone-terminal van kantoor 1 wordt nooit aangesproken. Uitvoer: data/k2/snapshot.json."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "k2" / "snapshot.json"
TERMINAL = Path(r"C:\MT5-ReadOnly\terminal64.exe")
MAGIC_ROBOT = {2028661: "K2_GroteBar"}


def utc_of(server_epoch) -> datetime:
    """MT5-tijden zijn servertijd (FTMO: New York-sluiting = 00:00, GMT+2/+3) → echte UTC."""
    try:
        from core.timeutil import server_epoch_to_utc_ny_close
        return server_epoch_to_utc_ny_close(float(server_epoch))
    except Exception:
        return datetime.fromtimestamp(server_epoch, timezone.utc)


def snapshot(mt5) -> dict:
    now = datetime.now(timezone.utc)
    snap = {"tijd_utc": now.isoformat(), "verbonden": False}
    if not mt5.initialize(path=str(TERMINAL)):
        snap["fout"] = f"FTMO-terminal niet bereikbaar: {mt5.last_error()}"
        return snap
    try:
        ti = mt5.terminal_info()
        if ti is None or Path(ti.path).resolve() != TERMINAL.parent.resolve():
            snap["fout"] = f"verkeerde terminal ({ti.path if ti else '?'}) — niets gelezen"
            return snap
        return lees(mt5, ti, snap, now)
    finally:
        mt5.shutdown()


def lees(mt5, ti, snap: dict | None = None, now: datetime | None = None) -> dict:
    """Momentopname bij een BESTAANDE koppeling (ook gebruikt door de K2-tak van de engine, tools/kantoor2_bewaker.py)."""
    now = now or datetime.now(timezone.utc)
    snap = snap if snap is not None else {"tijd_utc": now.isoformat()}
    a = mt5.account_info()
    snap["verbonden"] = True
    snap["account"] = {"login": a.login, "server": a.server, "saldo": a.balance, "equity": a.equity,
                       "valuta": a.currency, "demo": a.trade_mode == 0, "zwevend": a.profit,
                       "algo_toegestaan": bool(getattr(ti, "trade_allowed", False))}
    snap["posities"] = [{"ticket": p.ticket, "side": "BUY" if p.type == 0 else "SELL", "volume": p.volume,
                         "symbool": p.symbol, "open": p.price_open, "sl": p.sl or None, "tp": p.tp or None,
                         "koers": p.price_current, "winst": p.profit + p.swap, "robot": MAGIC_ROBOT.get(p.magic, "handmatig"),
                         "tijd_utc": utc_of(p.time).isoformat()}
                        for p in (mt5.positions_get() or [])]
    deals = mt5.history_deals_get(now - timedelta(days=3650), now + timedelta(days=1)) or []
    closed = [d for d in deals if d.entry in (1, 3) and d.type in (0, 1)]          # uitgang (OUT / OUT_BY)
    snap["gesloten"] = [{"ticket": d.position_id, "deal": getattr(d, "ticket", d.position_id),
                         "reden": {4: "SL", 5: "TP"}.get(getattr(d, "reason", None), ""), "side": "SELL" if d.type == 0 else "BUY", "volume": d.volume,
                         "symbool": d.symbol, "prijs": d.price, "winst": round(d.profit + d.swap + d.commission, 2),
                         "robot": MAGIC_ROBOT.get(d.magic, "handmatig"),
                         "tijd_utc": utc_of(d.time).isoformat()} for d in closed]
    entries = [d for d in deals if d.entry == 0 and d.type in (0, 1)][-20:]       # instappen = 'signalen' van kantoor 2
    snap["instappen"] = [{"ticket": d.position_id, "side": "BUY" if d.type == 0 else "SELL", "volume": d.volume,
                          "prijs": d.price, "robot": MAGIC_ROBOT.get(d.magic, "handmatig"),
                          "tijd_utc": utc_of(d.time).isoformat()} for d in entries]
    w = [x["winst"] for x in snap["gesloten"]]
    snap["totaal"] = {"n": len(w), "winst": round(sum(w), 2), "n_winst": sum(x > 0 for x in w),
                      "n_verlies": sum(x <= 0 for x in w)}
    return snap


def main() -> int:
    try:
        import MetaTrader5 as mt5
        snap = snapshot(mt5)
    except Exception as e:
        snap = {"tijd_utc": datetime.now(timezone.utc).isoformat(), "verbonden": False, "fout": repr(e)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    tmp.replace(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
