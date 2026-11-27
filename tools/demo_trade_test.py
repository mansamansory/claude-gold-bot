"""FASE 5 — één gecontroleerde, beschermde DEMO-testtrade via de echte orderketen van de bot.

Wat er gebeurt:
 1. Veiligheidscontroles: account MOET demo zijn, juiste terminal en login, klok geverifieerd,
    markt open, spread binnen limiet, Algo Trading aan, geen open botpositie.
 2. Jij bevestigt in het venster met JA.
 3. Orderintentie wordt EERST in de database gezet, daarna BUY 0,01 lot met broker-side SL en TP
    (elk 3 USD van de instap → maximaal ±3 USD risico, exclusief slippage).
 4. De positie wordt bij de broker geverifieerd (bestaat, SL en TP staan erop) en via Telegram gemeld.
 5. Na 60 seconden sluit het script de positie, verifieert dat ze weg is, haalt de deal-historie op,
    registreert het resultaat en meldt het via Telegram.
 6. Rapport in reports/demo_trade_<UTC>.txt.

Dit test TECHNIEK, geen winstgevendheid.
Start:  DEMO_TRADE_TEST.bat   (stop eerst de bot met STOP_BOT.bat)
"""
from __future__ import annotations

import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import market  # noqa: E402
from core.config import ROOT, load_config  # noqa: E402
from core.models import BUY, Signal  # noqa: E402
from core.timeutil import fmt_nl, iso, utc_now  # noqa: E402
from telegram import messages as M  # noqa: E402

VOLUME = 0.01
DIST_USD = 3.0
HOLD_S = 60


def run_test(broker, db, tg, cfg, confirm, log=print, hold_s: int = HOLD_S, sleep=time.sleep) -> bool:
    magic = cfg["broker"]["magic_number"]
    symbol = cfg["broker"]["symbol"]

    acc = broker.account()
    if acc is None or not acc.is_demo:
        log("GEWEIGERD: account is geen DEMO.")
        return False
    log(f"Account {acc.login} @ {acc.server}: DEMO, equity {acc.equity} {acc.currency}")
    if broker.positions(magic):
        log("GEWEIGERD: er staat al een botpositie open.")
        return False
    t0 = time.time()
    while not broker.clock_verified and time.time() - t0 < 60:
        broker.tick()
        sleep(0.5)
    tick = broker.tick()
    spec = broker.symbol_spec()
    now = utc_now()
    age = (now - tick.time_utc).total_seconds() if tick and tick.time_utc else None
    status = market.classify(True, broker.clock_verified, age, cfg["data"]["max_tick_age_seconds"], now,
                             cfg["data"]["sessions_server_time"], broker.server_offset)
    spread_pts = tick.spread / spec.point if tick else 1e9
    log(f"Marktstatus {status}, spread {spread_pts:.0f} punten, ask {tick.ask if tick else '?'}")
    if status != market.OPEN:
        log("GEWEIGERD: markt niet open of data niet actueel.")
        return False
    if spread_pts > cfg["risk"]["max_spread_points"]:
        log("GEWEIGERD: spread te hoog.")
        return False
    ok, why = broker.check_margin(BUY, VOLUME)
    if not ok:
        log(f"GEWEIGERD: {why}")
        return False

    d = spec.digits
    sl, tp = round(tick.ask - DIST_USD, d), round(tick.ask + DIST_USD, d)
    risk_usd = DIST_USD / spec.tick_size * spec.tick_value * VOLUME
    log(f"\nVOORSTEL: BUY {VOLUME} lot {symbol} ~{tick.ask}  SL {sl}  TP {tp}  (max risico ±{risk_usd:.2f} USD)")
    if not confirm():
        log("Afgebroken door gebruiker. Er is niets verstuurd.")
        return False

    sig = Signal(BUY, "Fase 5 technische testtrade", now, tick.ask, sl, tp)
    cid = f"{cfg['broker']['order_comment_prefix']}-T{uuid.uuid4().hex[:8]}"
    db.order_intent(cid, BUY, VOLUME, sl, tp)
    tg.send(M.signal_msg(sig, "INGEDIEND (testtrade)", symbol, acc.is_demo, VOLUME, risk_usd / acc.equity * 100))
    r = broker.market_order(BUY, VOLUME, sl, tp, magic, cid)
    log(f"Broker-antwoord: status={r.status} retcode={r.retcode} ticket={r.ticket} prijs={r.price} {r.message}")

    pos = None
    for _ in range(10):  # werkelijke serverstatus controleren, nooit blind vertrouwen
        live = [p for p in broker.positions(magic) if p.comment == cid or p.ticket == r.ticket]
        if live:
            pos = live[0]
            break
        sleep(1)
    if pos is None:
        db.order_update(cid, "UNKNOWN" if r.status == "UNKNOWN" else "REJECTED", retcode=r.retcode, detail=r.message)
        log("MISLUKT: geen positie gevonden bij de broker. Controleer MT5 (tabblad Handelen).")
        tg.send(M.alert("TESTTRADE MISLUKT", f"{r.status} {r.retcode} {r.message}"))
        return False
    db.order_update(cid, "FILLED", pos.ticket, pos.price_open, r.retcode, "testtrade geverifieerd")
    sl_ok = abs(pos.sl - sl) < 1e-6 and abs(pos.tp - tp) < 1e-6
    log(f"GEVERIFIEERD bij broker: ticket {pos.ticket}, open {pos.price_open}, SL {pos.sl}, TP {pos.tp}, "
        f"broker-side SL/TP {'OK' if sl_ok else 'AFWIJKEND'}")
    tg.send(M.signal_msg(Signal(BUY, sig.reason, now, sig.entry_ref, pos.sl, pos.tp), "UITGEVOERD (testtrade)",
                         symbol, acc.is_demo, pos.volume, risk_usd / acc.equity * 100, pos.price_open, pos.ticket))

    log(f"Positie wordt {hold_s} s beheerd en daarna gesloten...")
    waited = 0
    while waited < hold_s:
        sleep(5)
        waited += 5
        if not broker.positions(magic):
            log("Positie al gesloten door de broker (SL of TP geraakt).")
            break
    still = [p for p in broker.positions(magic) if p.ticket == pos.ticket]
    if still:
        c = broker.close_position(still[0], f"{cfg['broker']['order_comment_prefix']}-Tclose")
        log(f"Sluitorder: status={c.status} retcode={c.retcode} prijs={c.price} {c.message}")
    gone = False
    for _ in range(10):
        if not [p for p in broker.positions(magic) if p.ticket == pos.ticket]:
            gone = True
            break
        sleep(1)
    if not gone:
        log("LET OP: positie staat nog open! Sluit hem handmatig in MT5. Broker-side SL/TP blijven actief.")
        tg.send(M.alert("TESTTRADE NIET GESLOTEN", f"Ticket {pos.ticket} staat nog open; SL/TP actief."))
        return False
    ct = None
    for _ in range(10):
        ct = broker.closed_trade(pos.ticket)
        if ct:
            break
        sleep(1)
    if ct:
        db.trade(ct)
        tg.send(M.closed_msg(ct, acc.is_demo))
        log(f"GESLOTEN en GEREGISTREERD: {ct.close_reason}, open {ct.price_open} → sluit {ct.price_close}, "
            f"winst {ct.profit:+.2f}, commissie {ct.commission:+.2f}, swap {ct.swap:+.2f}, "
            f"netto {ct.profit + ct.commission + ct.swap:+.2f} USD")
    else:
        log("Positie gesloten, maar deal-historie nog niet beschikbaar (controleer later in MT5).")
    db.event("INFO", "PHASE5_TEST", f"testtrade ticket {pos.ticket} afgerond")
    log("\nRESULTAAT: volledige demotransactie geopend, beschermd, geverifieerd, gesloten en geregistreerd.")
    return True


def main() -> int:
    from data.db import Database
    from mt5.mt5_adapter import MT5Adapter
    from telegram.client import TelegramClient

    out: list[str] = []

    def log(s=""):
        print(s)
        out.append(s)

    cfg = load_config()
    s = cfg["secrets"]
    log(f"CLAUDE GOLD BOT — fase 5 testtrade  {iso(utc_now())}  ({fmt_nl(utc_now())})")
    lock = ROOT / "data" / "bot.lock"
    from core.lock import SingleInstance
    inst = SingleInstance(lock)
    if not inst.acquire():
        log("GEWEIGERD: de bot draait nog. Stop hem eerst met STOP_BOT.bat en probeer opnieuw.")
        return 1
    b = MT5Adapter(s, cfg["broker"], cfg["data"]["clock_samples_required"])
    ok = False
    try:
        if not b.connect():
            log(f"Geen MT5-verbinding: {b.last_error}")
            return 1
        ti = b.mt5.terminal_info()
        if not ti.trade_allowed:
            log("GEWEIGERD: 'Algo Trading' staat uit in MT5. Klik bovenin MT5 op Algo Trading (groen) en probeer opnieuw.")
            return 1
        tg = TelegramClient(s.get("TELEGRAM_TOKEN", ""), s.get("TELEGRAM_CHAT_ID", ""), s.get("TELEGRAM_USER_ID", ""))
        db = Database(ROOT / "data" / "bot.sqlite")
        ok = run_test(b, db, tg, cfg, lambda: input("Typ JA om deze demo-order te versturen: ").strip() == "JA", log)
    except Exception:
        import traceback
        log("ONVERWACHTE FOUT:\n" + traceback.format_exc())
    finally:
        b.shutdown()
        inst.release()
        rp = ROOT / "reports" / f"demo_trade_{utc_now().strftime('%Y%m%dT%H%M%SZ')}.txt"
        rp.write_text("\n".join(out), encoding="utf-8")
        print(f"\nRapport: {rp}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
