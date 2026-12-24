"""Opmaak van Telegram-berichten. Tijden in Nederlandse tijd (alleen presentatie)."""
from __future__ import annotations

from datetime import timedelta

from core.timeutil import fmt_nl, to_nl, utc_now

HEADER = "CLAUDE GOLD BOT"
LEG_NAMES = {"G1": "G1 · weekend-long", "W3": "W3 · maandag-short", "R": "R · trendomslag",
             "AI": "AI-handelaar (ONBEWEZEN)", "DAG": "DAG · daghandel (ONBEWEZEN)",
             "AIDAG": "AIDAG · eigen AI-daghandelpositie (ONBEWEZEN)",
             "TL": "TL · trendlijn-koop v2 (ONBEWEZEN)", "handmatig": "handmatig"}


def leg_line(meta: dict) -> str:
    leg = (meta or {}).get("leg")
    if not leg:
        return ""
    line = f"Strategie: {LEG_NAMES.get(leg, leg)}"
    if leg in ("AI", "AIDAG") and (meta or {}).get("vertrouwen") is not None:
        line += f" · vertrouwen {float(meta['vertrouwen']):.2f}"
    return line


def _acct(is_demo: bool) -> str:
    return "DEMO" if is_demo else "LIVE"


def signal_msg(sig, status: str, symbol: str, is_demo: bool, volume=None, risk_pct=None,
               price=None, ticket=None) -> str:
    """status: VOORGESTELD (signaal) / INGEDIEND (order verstuurd) / UITGEVOERD (bevestigd)."""
    lines = [HEADER, "", f"Instrument: {symbol}", f"Richting: {sig.action}", f"Status: {status}",
             f"Entry: {price if price is not None else f'~{sig.entry_ref:.2f} (referentie)'}",
             f"Stop-loss: {sig.sl:.2f}", f"Take-profit: {sig.tp:.2f}" if sig.tp else "Take-profit: geen (meeloopstop)"]
    if volume is not None:
        lines.append(f"Lotgrootte: {volume}")
    if risk_pct is not None:
        lines.append(f"Risico: {risk_pct:.2f}%")
    if sig.entry_ref and sig.sl and sig.tp and abs(sig.entry_ref - sig.sl) > 0:
        lines.append(f"Verhouding: doel = {abs(sig.tp - sig.entry_ref) / abs(sig.entry_ref - sig.sl):.1f}× de stop (R)")
    ll = leg_line(sig.meta)
    if ll:
        lines.append(ll)
    lines.append(f"Reden: {sig.reason}")
    if sig.meta.get("news"):
        lines.append(f"Nieuws: {sig.meta['news']}")
    if ticket:
        lines.append(f"Order-ID: {ticket}")
    lines += [f"Tijd: {fmt_nl(utc_now())}", f"Account: {_acct(is_demo)}"]
    return "\n".join(lines)


def button_signal_msg(sig, symbol: str, price: float, sl: float, tp: float, volume, risk_pct: float,
                      expiry_utc, test: bool = False) -> str:
    """Compact signaalbericht voor de telefoon, bedoeld om met één knop te bevestigen."""
    buy = sig.action == "BUY"
    head = "🟢 KOOP" if buy else "🔴 VERKOOP"
    risk = abs(price - sl)
    rr = abs(tp - price) / risk if risk else 0
    lines = [f"{HEADER}{'  ·  TESTBERICHT' if test else ''}", "",
             f"{head} {symbol}  ·  DEMO  ·  VOORGESTELD", "━━━━━━━━━━━━━━",
             f"Instap  ≈ {price:.2f}",
             f"Stop    {sl:.2f}   ({'-' if buy else '+'}{risk:.2f})",
             f"Doel    {tp:.2f}   ({'+' if buy else '-'}{abs(tp - price):.2f})  ·  {rr:.1f}R",
             f"Lot {volume}  ·  risico {risk_pct:.2f}%", "━━━━━━━━━━━━━━",
             f"Reden: {sig.reason}"]
    if sig.meta.get("news"):
        lines.append(f"Nieuws: {sig.meta['news']}")
    lines += ["", f"⏱ Knop geldig tot {to_nl(expiry_utc):%H:%M} (NL-tijd)",
              "Tik = directe order in MT5 met deze stop en dit doel. Alle veiligheidschecks gebeuren opnieuw."]
    if test:
        lines.append("\n🧪 TEST: de knoppen plaatsen GEEN order.")
    return "\n".join(lines)


def button_rows(action: str, volume, pid: str, test: bool = False) -> list[list[tuple[str, str]]]:
    """Twee rijen: grote bevestigknop bovenaan, overslaan eronder (minder kans op mis-tikken)."""
    word, icon = ("KOPEN", "🟢") if action == "BUY" else ("VERKOPEN", "🔴")
    t = "t" if test else ""
    return [[(f"{icon} {word} · {volume} lot", f"{t}x:{pid}")],
            [("❌ Overslaan", f"{t}s:{pid}")]]


REASONS = {"SL": "stop-loss geraakt", "TP": "doel bereikt", "BOT": "door de bot gesloten",
           "ONBEKEND": "reden onbekend", "": "reden onbekend"}


def closed_msg(t, is_demo: bool, leg: str | None = None, r: float | None = None) -> str:
    net = t.profit + t.commission + t.swap
    icon = "✅" if net > 0 else "❌" if net < 0 else "➖"
    lines = [HEADER, "", f"{icon} Positie GESLOTEN — {REASONS.get(t.close_reason, t.close_reason)}"]
    if leg:
        lines.append(f"Strategie: {LEG_NAMES.get(leg, leg)}")
    lines += [f"Richting: {t.side}", f"Volume: {t.volume}", f"Open: {t.price_open:.2f}  Sluit: {t.price_close:.2f}",
              f"Netto resultaat: {net:+.2f}" + (f"  ({r:+.2f}R)" if r is not None else ""), f"Order-ID: {t.ticket}",
              f"Tijd: {fmt_nl(t.close_utc)}", f"Account: {_acct(is_demo)}"]
    return "\n".join(lines)


def alert(kind: str, text: str) -> str:
    return f"{HEADER}\n\n⚠️ {kind}\n{text}\nTijd: {fmt_nl(utc_now())}"


HELP = """CLAUDE GOLD BOT — commando's
⭐ /alles — ALLES IN ÉÉN BERICHT (status, account, posities, resultaat, strategie, gezondheid) + knoppen

BEDIENING
/botuit · /botaan — hele bot uit / aan
/auto — automatische handel AAN/UIT (alleen demo)
/pause · /resume — nieuwe trades blokkeren / hervatten
/stop — automatische handel uit (vraagt /confirm)

INFORMATIE
/status — systeemstatus
/price — actuele goudprijs
/grafiek [M5|M15|H1|H4] — koersgrafiek met posities en signalen
/regime — trendstand uur (H1) en dag (D1), met omslagmeldingen
/leren — leerlus G1/W3 + R (varianten, rem, voorstellen); /leren aan G1|W3|R = rem uit
/balance — saldo en equity
/positions — open botposities
/performance — handelsresultaten
/report — dagrapport
/week — weekrapport (ook elke zondag 18:00)
/s1 — stand S1-observatie (Aziatisch blok, geen orders)
/g1 — stand G1-weekendobservatie (geen orders)
/dag — daghandel (DAG): instapvariant, vandaag, opgeteld sinds vrijgave, geblokkeerd ja/nee
/dag_vrijgeven — DAG weer vrijgeven na de blokkade (−€50 opgeteld); teller begint opnieuw
/aidag — eigen AI-daghandelpositie (AIDAG): vandaag, opgeteld sinds vrijgave, geblokkeerd ja/nee, keuzes van de AI
/tl — trendlijn-koop (TL, ONBEWEZEN): wachtende koopstops
/wt — weektrend (papieren meting, geen orders)
/k4 — kantoor 4 (papier): doel, kas en wat hij leert (/doel doet hetzelfde)
/aidag_vrijgeven — AIDAG weer vrijgeven na de blokkade (−€50 opgeteld); teller begint opnieuw
/health — gezondheid van bot, data, back-ups, schijf en waakhond
/btc — BTC-EUR analyse (informatief, alleen lezen)
/testknop — testbericht met knoppen (plaatst geen order)
/k2 — kantoor 2 (FTMO-demo): status, bewaking, bewijs GroteBar, schaduw
/k2_reset — K2-veiligheidsstop (totaalverlies) opheffen
/trade <reden> (of /dagboek <reden>) — noteer waarom je een handmatige trade zet; wordt aan die trade gekoppeld
/handmatig — analyse van jouw handmatige trades (per sessie, richting, trend)
/ai — AI-trader (Claude): status en laatste beslissingen; /ai aan|uit
/bewijs — echte demoresultaten per strategie + handmatig, met hoeveel trades nog nodig zijn
/deelnemen — delen met de hoofd-engine: status; /deelnemen aan|uit (zie DEELNEMEN.md)
/publiceer [notities] — (beheerder) nieuwste deelpakket aanbieden; /publiceer intrekken
/dagboek — laatste 10 notities uit je tradedagboek
/strategy — actieve strategie
/news — nieuwsbriefing goud en USD
/mode — huidige handelsmodus
/help — dit overzicht"""


def news_briefing(svc, now, price=None, title="NIEUWSBRIEFING") -> str:
    """Ochtend-/avondbriefing: kalender (high-impact USD), sentiment en belangrijkste koppen."""
    snap = svc.snapshot()
    lines = [HEADER, "", f"📰 {title} — {fmt_nl(now)}"]
    if price:
        lines.append(f"Goud (XAUUSD): {price:.2f}")
    sent, n = svc.sentiment(now, 12)
    label = "goudpositief" if sent > 0.15 else "goudnegatief" if sent < -0.15 else "neutraal"
    lines.append(f"Sentiment koppen 12u: {sent:+.2f} ({label}, {n} koppen) — observatie, stuurt geen orders")
    up = [e for e in svc.relevant_events(snap) if now <= e.time_utc <= now + timedelta(hours=36)]
    lines.append("")
    lines.append("Komende high-impact USD-events (36u):" if up else "Geen high-impact USD-events in de komende 36u.")
    for e in up[:8]:
        extra = f" (verw. {e.forecast}, vorige {e.previous})" if e.forecast or e.previous else ""
        lines.append(f"• {fmt_nl(e.time_utc)[:16]} {e.title}{extra}")
    if snap.headlines:
        lines += ["", "Belangrijkste koppen:"]
        top = sorted(snap.headlines[:40], key=lambda h: -abs(h.score))[:6]
        for h in top:
            arrow = "▲" if h.score > 0 else "▼" if h.score < 0 else "•"
            lines.append(f"{arrow} {h.title[:110]} ({h.source})")
    if snap.errors:
        lines += ["", "Let op, bronnen niet bereikbaar: " + ", ".join(x.split(':')[0] for x in snap.errors)]
    if snap.updated_utc is None:
        lines.append("Nieuwsfeed nog niet geladen.")
    return "\n".join(lines)
