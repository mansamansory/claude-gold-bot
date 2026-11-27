"""FASE 2 — verbindingstest op Windows. Voert GEEN orders uit.

Controleert: MT5-verbinding, demo-account, XAUUSD-specificaties, tijdsemantiek
(gemeten serverklok-offset), actualiteit van ticks/candles en een Telegram-testbericht.
Schrijft een rapport naar reports/connection_check_<UTC>.txt.

Start:  python tools\\check_connection.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT, load_config  # noqa: E402
from core.timeutil import fmt_nl, iso, utc_now  # noqa: E402
from telegram.client import TelegramClient  # noqa: E402

out: list[str] = []


def p(line: str = "") -> None:
    print(line)
    out.append(line)


def run() -> int:
    cfg = load_config()
    s = cfg["secrets"]
    p(f"CLAUDE GOLD BOT — verbindingstest  {iso(utc_now())}  ({fmt_nl(utc_now())})")
    if s.get("MT5_LOGIN") in (None, "", "12345678") or "voorbeeld" in s.get("TELEGRAM_TOKEN", ""):
        p("FOUT: config/secrets.env bevat nog de voorbeeldwaarden. Vul in, sla op (Ctrl+S) en probeer opnieuw.")
        return 1
    try:
        from mt5.mt5_adapter import MT5Adapter
        b = MT5Adapter(s, cfg["broker"], cfg["data"]["clock_samples_required"])
    except ImportError:
        p("FOUT: package MetaTrader5 niet geïnstalleerd. Draai eerst INSTALL.bat.")
        return 1
    if not b.connect():
        p(f"FOUT: geen verbinding met MT5: {b.last_error}")
        try:
            ti, ai = b.mt5.terminal_info(), b.mt5.account_info()
            if ti:
                p(f"Terminal: {ti.path}  verbonden={ti.connected}")
            if ai:
                p(f"Account: {ai.login} @ {ai.server}")
            gold = b.mt5.symbols_get("*XAU*") or ()
            p("Beschikbare goudsymbolen: " + (", ".join(g.name for g in gold) or "geen"))
            for g in gold:
                t = b.mt5.symbol_info_tick(g.name)
                if t:
                    p(f"  {g.name}: bid {t.bid} ask {t.ask}  ruwe tick-epoch {t.time}  (nu {int(time.time())})")
        except Exception as e:
            p(f"Extra diagnose mislukt: {e}")
        return 1
    ti = b.mt5.terminal_info()
    p(f"Terminal: {ti.name} build {b.mt5.version()}  verbonden={ti.connected}  algo-trading={ti.trade_allowed}")
    a = b.account()
    p(f"Account: {a.login} @ {a.server}  valuta={a.currency}  DEMO={a.is_demo}  equity={a.equity}")
    if not a.is_demo:
        p("WAARSCHUWING: dit is GEEN demo-account. De bot zal niet automatisch handelen.")
    sp = b.symbol_spec()
    p(f"Symbool: {sp}")

    p("\nTijdsemantiek meten (max 60 s, wacht op nieuwe ticks)...")
    t0 = time.time()
    while time.time() - t0 < 60 and not b.clock.verified:
        b.tick()
        time.sleep(0.5)
    if not b.clock.verified:
        p("KLOK NIET GEVERIFIEERD: geen nieuwe ticks binnen 60 s (markt gesloten?) of systeemklok wijkt af.")
        p("Controleer Windows-tijd: Instellingen > Tijd en taal > 'Nu synchroniseren'. Probeer opnieuw tijdens markturen.")
    else:
        off = b.clock.offset_seconds
        p(f"Gemeten verschil MT5-tijdstempel t.o.v. UTC: {off} s = {off / 3600:+.2f} uur")
        t = b.tick()
        age = (utc_now() - t.time_utc).total_seconds()
        p(f"Laatste tick: bid={t.bid} ask={t.ask} spread={t.spread:.2f}  UTC={iso(t.time_utc)}  NL={fmt_nl(t.time_utc)}  leeftijd={age:.1f}s")
        for tf in ("M1", "M5", "M15"):
            cs = b.candles(tf, 3)
            p(f"{tf} laatste candle open UTC={iso(cs[-1].open_utc)} NL={fmt_nl(cs[-1].open_utc)} close={cs[-1].close}")
        hist = b.candles("M1", 100000)
        if hist:
            p(f"Beschikbare M1-historie: {len(hist)} candles vanaf {iso(hist[0].open_utc)}")
    b.shutdown()

    p("\nTelegram-test...")
    tg = TelegramClient(s.get("TELEGRAM_TOKEN", ""), s.get("TELEGRAM_CHAT_ID", ""))
    if not tg.enabled:
        p("Telegram niet ingesteld (TOKEN/CHAT_ID ontbreekt in config/secrets.env). Zie tools/telegram_setup.py")
    else:
        ok = tg.send(f"CLAUDE GOLD BOT\n\nVerbindingstest OK\nTijd: {fmt_nl(utc_now())}")
        p("Telegram-bericht verstuurd: " + ("JA — controleer je telefoon" if ok else "NEE (zie logregels)"))

    return 0


def main() -> int:
    code = 1
    try:
        code = run()
    except Exception:
        import traceback
        p("ONVERWACHTE FOUT:\n" + traceback.format_exc())
    finally:
        rp = ROOT / "reports" / f"connection_check_{utc_now().strftime('%Y%m%dT%H%M%SZ')}.txt"
        rp.write_text("\n".join(out), encoding="utf-8")
        print(f"\nRapport opgeslagen: {rp}")
    return code


if __name__ == "__main__":
    sys.exit(main())
