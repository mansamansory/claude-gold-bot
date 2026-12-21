"""KANTOOR 2 — handmatige orders van de eigenaar via het dashboard (eigenaar 21-12-2026 11:28: "bij de buy/sell-kolom
kiezen of ik op K1, K2 of beide zet"). Wordt per verzoek door het dashboard gestart als APART proces, zodat het
dashboard zelf aan de Pepperstone-terminal (kantoor 1) gekoppeld blijft.

Vaste controles (zelfde als kantoor 1, core/engine._dash_order_one):
- alleen de FTMO-terminal C:\\MT5-ReadOnly\\terminal64.exe (pad wordt gecontroleerd), nooit Pepperstone;
- alleen een DEMO-account (trade_mode 0); live is geblokkeerd;
- verzoek hooguit 20 s oud; lot 0,01 t/m max_lot (dashboard_handel.max_lot, standaard 0,10);
- stop-loss verplicht (1–100 USD koersafstand), take-profit 0 of 1–300 USD;
- posities krijgen magic 0 (= handmatig); sluiten kan ALLEEN voor handmatige posities — de robot K2_GroteBar
  (magic 2028661) wordt nooit aangeraakt.
Verzoeken: data/handel_k2/verzoek_<id>.json → resultaat_<id>.json. Daarna een verse momentopname (kantoor2_monitor)."""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DIR = ROOT / "data" / "handel_k2"
TERMINAL = Path(r"C:\MT5-ReadOnly\terminal64.exe")
SYMBOL = "XAUUSD"
MAGIC_HAND = 0


def _cfg() -> dict:
    try:
        return json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8")).get("dashboard_handel", {})
    except (OSError, ValueError):
        return {}


def _symbol(mt5) -> str | None:
    if mt5.symbol_select(SYMBOL, True) and mt5.symbol_info(SYMBOL):
        return SYMBOL
    for s in mt5.symbols_get("*XAUUSD*") or []:
        if mt5.symbol_select(s.name, True):
            return s.name
    return None


def _send(mt5, req: dict):
    """Probeer de vulmethoden die de broker toestaat (FOK → IOC → RETURN)."""
    last = None
    for fill in (mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN):
        r = mt5.order_send({**req, "type_filling": fill})
        if r is not None and r.retcode == mt5.TRADE_RETCODE_DONE:
            return r, None
        last = r
        if r is not None and r.retcode != 10030:          # 10030 = vulmethode niet ondersteund → volgende proberen
            break
    if last is None:
        return None, f"geen antwoord ({mt5.last_error()})"
    hint = " — zet in de FTMO-terminal 'Algo Trading' aan" if last.retcode == 10027 else ""
    return None, f"{last.retcode} {last.comment}{hint}"


def verwerk(mt5, req: dict, now: datetime, cfg: dict) -> dict:
    try:
        age = (now - datetime.fromisoformat(req.get("ts_utc"))).total_seconds()
    except Exception:
        age = 1e9
    if age > float(cfg.get("max_leeftijd_s", 20)):
        return {"ok": False, "detail": "K2: verzoek te oud (niet uitgevoerd)"}
    a = mt5.account_info()
    if a is None or a.trade_mode != 0:
        return {"ok": False, "detail": "K2: alleen op een demo-account (live is geblokkeerd)"}
    sym = _symbol(mt5)
    if not sym:
        return {"ok": False, "detail": "K2: XAUUSD niet gevonden in de FTMO-terminal"}
    if req.get("soort") == "sluit":
        try:
            ticket = int(req.get("ticket"))
        except (TypeError, ValueError):
            return {"ok": False, "detail": "K2: ongeldig ticket"}
        pos = next(iter(mt5.positions_get(ticket=ticket) or []), None)
        if pos is None:
            return {"ok": False, "detail": f"K2: positie {ticket} niet (meer) open"}
        if pos.magic != MAGIC_HAND:
            return {"ok": False, "detail": "K2: dit is een positie van de robot — die sluit de app niet"}
        t = mt5.symbol_info_tick(pos.symbol)
        side_close = mt5.ORDER_TYPE_SELL if pos.type == 0 else mt5.ORDER_TYPE_BUY
        r, err = _send(mt5, {"action": mt5.TRADE_ACTION_DEAL, "symbol": pos.symbol, "volume": pos.volume,
                             "type": side_close, "position": ticket, "price": t.bid if pos.type == 0 else t.ask,
                             "deviation": 30, "magic": MAGIC_HAND, "comment": "CGB-HAND-k2-sluit",
                             "type_time": mt5.ORDER_TIME_GTC})
        if err:
            return {"ok": False, "detail": f"K2: sluiten mislukt: {err}"}
        return {"ok": True, "ticket": ticket, "prijs": r.price,
                "detail": f"K2 positie {ticket} {'BUY' if pos.type == 0 else 'SELL'} {pos.volume} gesloten @ {r.price}"}
    if req.get("soort") != "open":
        return {"ok": False, "detail": "K2: onbekend verzoek"}
    side = req.get("side")
    if side not in ("BUY", "SELL"):
        return {"ok": False, "detail": "K2: richting moet BUY of SELL zijn"}
    try:
        lot = round(float(req.get("lot")), 2)
        sl_usd = float(req.get("sl_usd"))
        tp_usd = float(req.get("tp_usd") or 0)
    except (TypeError, ValueError):
        return {"ok": False, "detail": "K2: ongeldige invoer"}
    max_lot = float(cfg.get("max_lot", 0.10))
    if not 0.01 <= lot <= max_lot:
        return {"ok": False, "detail": f"K2: lot moet tussen 0,01 en {max_lot:.2f} liggen"}
    if not 1 <= sl_usd <= 100 or not (tp_usd == 0 or 1 <= tp_usd <= 300):
        return {"ok": False, "detail": "K2: stop-loss 1–100 USD afstand verplicht; take-profit 0 of 1–300 USD"}
    t = mt5.symbol_info_tick(sym)
    if t is None or not t.bid:
        return {"ok": False, "detail": "K2: geen koers (markt dicht?)"}
    px = t.ask if side == "BUY" else t.bid
    sg = 1 if side == "BUY" else -1
    sl = round(px - sg * sl_usd, 2)
    tp = round(px + sg * tp_usd, 2) if tp_usd else 0.0
    r, err = _send(mt5, {"action": mt5.TRADE_ACTION_DEAL, "symbol": sym, "volume": lot,
                         "type": mt5.ORDER_TYPE_BUY if side == "BUY" else mt5.ORDER_TYPE_SELL, "price": px,
                         "sl": sl, "tp": tp, "deviation": 30, "magic": MAGIC_HAND, "comment": "CGB-HAND-k2",
                         "type_time": mt5.ORDER_TIME_GTC})
    if err:
        return {"ok": False, "detail": f"K2: order niet uitgevoerd: {err}"}
    return {"ok": True, "ticket": r.order, "prijs": r.price,
            "detail": f"K2 {side} {lot} @ {r.price} · SL {sl:.2f}" + (f" · TP {tp:.2f}" if tp else " · geen TP")}


def _schrijf(rid: str, res: dict) -> None:
    res["id"] = rid
    tmp = DIR / f"_{rid}.res.tmp"
    tmp.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    tmp.replace(DIR / f"resultaat_{rid}.json")


def main() -> int:
    files = sorted(DIR.glob("verzoek_*.json"))[:5] if DIR.exists() else []
    if not files:
        return 0
    reqs = []
    for f in files:
        rid = f.stem.split("_", 1)[1]
        try:
            reqs.append((rid, json.loads(f.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            reqs.append((rid, {}))
        f.unlink(missing_ok=True)
    cfg = _cfg()
    try:
        import MetaTrader5 as mt5
    except Exception as e:
        for rid, _ in reqs:
            _schrijf(rid, {"ok": False, "detail": f"K2: MetaTrader5-pakket ontbreekt ({e})"})
        return 1
    if not mt5.initialize(path=str(TERMINAL), timeout=20000):
        for rid, _ in reqs:
            _schrijf(rid, {"ok": False, "detail": f"K2: FTMO-terminal niet bereikbaar ({mt5.last_error()})"})
        return 1
    try:
        ti = mt5.terminal_info()
        goed = ti is not None and Path(ti.path).resolve() == TERMINAL.parent.resolve()
        for rid, req in reqs:
            if not goed:
                res = {"ok": False, "detail": "K2: verkeerde terminal — niets uitgevoerd"}
            else:
                try:
                    res = verwerk(mt5, req, datetime.now(timezone.utc), cfg)
                except Exception as e:
                    res = {"ok": False, "detail": f"K2: fout {e!r}"}
            _schrijf(rid, res)
            (ROOT / "data" / "k2").mkdir(parents=True, exist_ok=True)
            with open(ROOT / "data" / "k2" / "handel.log", "a", encoding="utf-8") as lg:
                lg.write(f"{datetime.now(timezone.utc).isoformat()} {req.get('soort')} {req.get('side', '')} "
                         f"{req.get('lot', '')} {req.get('ticket', '')}: {res.get('detail')}\n")
    finally:
        mt5.shutdown()
    try:                                                     # verse momentopname zodat de app de positie meteen ziet
        from tools import kantoor2_monitor
        kantoor2_monitor.main()
    except Exception:
        pass
    for f in DIR.glob("resultaat_*.json"):                   # oude resultaten opruimen
        try:
            if time.time() - f.stat().st_mtime > 600:
                f.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
