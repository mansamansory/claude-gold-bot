"""Opmaak van Telegram-berichten. Tijden in Nederlandse tijd (alleen presentatie)."""
from __future__ import annotations

from core.timeutil import fmt_nl, utc_now

HEADER = "CLAUDE GOLD BOT"


def _acct(is_demo: bool) -> str:
    return "DEMO" if is_demo else "LIVE"


def signal_msg(sig, status: str, symbol: str, is_demo: bool, volume=None, risk_pct=None,
               price=None, ticket=None) -> str:
    """status: VOORGESTELD (signaal) / INGEDIEND (order verstuurd) / UITGEVOERD (bevestigd)."""
    lines = [HEADER, "", f"Instrument: {symbol}", f"Richting: {sig.action}", f"Status: {status}",
             f"Entry: {price if price is not None else f'~{sig.entry_ref:.2f} (referentie)'}",
             f"Stop-loss: {sig.sl:.2f}", f"Take-profit: {sig.tp:.2f}"]
    if volume is not None:
        lines.append(f"Lotgrootte: {volume}")
    if risk_pct is not None:
        lines.append(f"Risico: {risk_pct:.2f}%")
    lines += ["Kwaliteitsscore: n.v.t. (AI nog niet gevalideerd)", f"Reden: {sig.reason}"]
    if ticket:
        lines.append(f"Order-ID: {ticket}")
    lines += [f"Tijd: {fmt_nl(utc_now())}", f"Account: {_acct(is_demo)}"]
    return "\n".join(lines)


def closed_msg(t, is_demo: bool) -> str:
    net = t.profit + t.commission + t.swap
    return "\n".join([HEADER, "", f"Positie GESLOTEN ({t.close_reason})", f"Richting: {t.side}",
                      f"Volume: {t.volume}", f"Open: {t.price_open:.2f}  Sluit: {t.price_close:.2f}",
                      f"Netto resultaat: {net:+.2f}", f"Order-ID: {t.ticket}",
                      f"Tijd: {fmt_nl(t.close_utc)}", f"Account: {_acct(is_demo)}"])


def alert(kind: str, text: str) -> str:
    return f"{HEADER}\n\n⚠️ {kind}\n{text}\nTijd: {fmt_nl(utc_now())}"


HELP = """CLAUDE GOLD BOT — commando's
/status — systeemstatus
/price — actuele goudprijs
/balance — saldo en equity
/positions — open botposities
/performance — handelsresultaten
/report — dagrapport
/strategy — actieve strategie
/mode — huidige handelsmodus
/pause — nieuwe trades blokkeren
/resume — gecontroleerd hervatten
/stop — automatische handel uitschakelen (vraagt bevestiging)
/help — dit overzicht"""
