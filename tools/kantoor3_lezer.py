"""KANTOOR 3 — LIVE-account bij Fusion Markets, ALLEEN LEZEN (eigenaar 21-12-2026 12:20).

"Dit account is live en er mogen ABSOLUUT NOG GEEN BESLISSINGEN over genomen worden vanuit de engine, bot of AI."
Dit proces leest daarom alleen: saldo/equity/marge, open posities en orders (met SL/TP en notities), gesloten trades,
stortingen/opnames (voor de equitycurve) en de koers. Het krijgt het MetaTrader5-pakket alleen via
core.alleen_lezen.AlleenLezen: order_send en alles wat iets wijzigt is daar technisch geblokkeerd.
De engine, de AI en de K2-tak lezen niets van kantoor 3. Uitvoer: data/k3/snapshot.json (voor de app), elke ~10 s.
Koppelt ALLEEN aan C:\\Program Files\\Fusion Markets MetaTrader 5\\terminal64.exe (pad wordt gecontroleerd).
Notities: MetaTrader bewaart een notitie bij een order/positie als 'comment' — die worden meegelezen (ook als ze op de
telefoon zijn gezet). Tekeningen/notities op een grafiek in de telefoon-app worden door MetaQuotes NIET gesynchroniseerd
en zijn dus niet leesbaar.
Start/herstart: waakhond (ensure_k3_lezer). Eén exemplaar tegelijk (data/k3/lezer.lock)."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
K3 = ROOT / "data" / "k3"
TERMINAL = Path(r"C:\Program Files\Fusion Markets MetaTrader 5\terminal64.exe")
import re
SYS_NOTITIE = re.compile(r"^\[(sl|tp|so)\b.*\]$", re.I)     # automatische servernotitie, geen notitie van de eigenaar
REDEN = {0: "pc", 1: "telefoon", 2: "web", 3: "robot", 4: "SL", 5: "TP", 6: "stop-out"}


def log(msg: str) -> None:
    K3.mkdir(parents=True, exist_ok=True)
    with open(K3 / "lezer.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now(timezone.utc).isoformat()} {msg}\n")


class Klok:
    """Servertijd → UTC. Gemeten aan een verse tick (hele uren); anders de regel 'New York + 7 uur'."""
    def __init__(self):
        self.offset = None

    def meet(self, tick_time: float, nu: float) -> None:
        d = tick_time - nu
        uren = round(d / 3600)
        if abs(d - uren * 3600) < 120 and -12 <= uren <= 14:
            self.offset = uren * 3600

    def utc(self, server_epoch: float) -> datetime:
        if self.offset is not None:
            return datetime.fromtimestamp(server_epoch - self.offset, timezone.utc)
        from core.timeutil import server_epoch_to_utc_ny_close
        try:
            return server_epoch_to_utc_ny_close(float(server_epoch))
        except ValueError:
            return datetime.fromtimestamp(server_epoch - 7200, timezone.utc)


def lees(m, ti, klok: Klok, now: datetime) -> dict:
    a = m.account_info()
    tick = m.symbol_info_tick("XAUUSD")
    if tick is not None and tick.time:
        klok.meet(float(tick.time), now.timestamp())
    u = lambda t: klok.utc(t).isoformat()
    snap = {"tijd_utc": now.isoformat(), "verbonden": True, "alleen_lezen": True,
            "account": {"login_kort": "…" + str(a.login)[-3:], "server": a.server, "saldo": a.balance, "equity": a.equity,
                        "marge": a.margin, "vrije_marge": a.margin_free, "marge_niveau": a.margin_level,
                        "zwevend": a.profit, "valuta": a.currency, "hefboom": a.leverage, "live": a.trade_mode == 2,
                        "demo": a.trade_mode == 0},
            "server_offset_uur": None if klok.offset is None else klok.offset // 3600,
            "koers": {"bid": tick.bid, "ask": tick.ask} if tick is not None else None}
    snap["posities"] = [{"ticket": p.ticket, "symbool": p.symbol, "side": "BUY" if p.type == 0 else "SELL",
                         "volume": p.volume, "open": p.price_open, "sl": p.sl or None, "tp": p.tp or None,
                         "koers": p.price_current, "winst": round(p.profit + p.swap, 2), "swap": p.swap,
                         "notitie": p.comment or "", "bron": REDEN.get(getattr(p, "reason", -1), ""),
                         "tijd_utc": u(p.time)} for p in (m.positions_get() or [])]
    snap["orders"] = [{"ticket": o.ticket, "symbool": o.symbol, "type": o.type, "volume": o.volume_current,
                       "prijs": o.price_open, "sl": o.sl or None, "tp": o.tp or None, "notitie": o.comment or "",
                       "tijd_utc": u(o.time_setup)} for o in (m.orders_get() or [])]
    deals = m.history_deals_get(now - timedelta(days=3650), now + timedelta(days=1)) or []
    saldo, punten, gesloten, notities, stortingen = 0.0, [], [], [], []
    for d in deals:
        bedrag = d.profit + d.swap + d.commission + getattr(d, "fee", 0.0)
        if d.type in (0, 1) and d.entry in (1, 3):            # uitgang van een trade
            gesloten.append({"ticket": d.position_id, "deal": d.ticket, "symbool": d.symbol,
                             "side": "SELL" if d.type == 0 else "BUY", "volume": d.volume, "prijs": d.price,
                             "winst": round(bedrag, 2), "reden": REDEN.get(d.reason, ""),
                             "notitie": "" if SYS_NOTITIE.match(d.comment or "") else (d.comment or ""),
                             "tijd_utc": u(d.time)})
        if d.type not in (0, 1) or d.entry in (1, 3) or bedrag:
            saldo += bedrag
            punten.append({"tijd_utc": u(d.time), "saldo": round(saldo, 2),
                           "soort": "storting/opname" if d.type == 2 else "trade"})
        if d.type == 2:                                          # storting (+) of opname (−) — alleen het bedrag
            stortingen.append({"tijd_utc": u(d.time), "bedrag": round(bedrag, 2)})
        if d.comment and d.type in (0, 1) and not SYS_NOTITIE.match(d.comment):
            notities.append({"tijd_utc": u(d.time), "symbool": d.symbol, "tekst": d.comment,
                             "bron": REDEN.get(d.reason, "")})
    for p in snap["posities"]:
        if p["notitie"] and not SYS_NOTITIE.match(p["notitie"]):
            notities.append({"tijd_utc": p["tijd_utc"], "symbool": p["symbool"], "tekst": p["notitie"], "bron": "open positie"})
    snap["gesloten"] = gesloten[-500:]
    snap["saldo_punten"] = punten[-1000:]
    snap["stortingen"] = stortingen[-100:]
    snap["notities"] = sorted(notities, key=lambda x: x["tijd_utc"])[-50:]
    vandaag = now.replace(hour=0, minute=0, second=0, microsecond=0)
    w = [g["winst"] for g in gesloten]
    snap["totaal"] = {"n": len(w), "winst": round(sum(w), 2), "n_winst": sum(x > 0 for x in w),
                      "n_verlies": sum(x <= 0 for x in w),
                      "vandaag_gesloten": round(sum(g["winst"] for g in gesloten if g["tijd_utc"] >= vandaag.isoformat()), 2)}
    return snap


def schrijf(data: dict) -> None:
    K3.mkdir(parents=True, exist_ok=True)
    tmp = K3 / "snapshot.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(K3 / "snapshot.json")


def main() -> int:
    from core.alleen_lezen import AlleenLezen
    from core.lock import SingleInstance
    lock = SingleInstance(K3 / "lezer.lock")
    if not lock.acquire():
        return 0
    import MetaTrader5 as _mt5
    m = AlleenLezen(_mt5)
    klok, verbonden = Klok(), False
    bron = [Path(__file__), ROOT / "core" / "alleen_lezen.py"]
    mt0 = [f.stat().st_mtime for f in bron]
    log("lezer gestart (alleen lezen)")
    while True:
        now = datetime.now(timezone.utc)
        (K3 / "lezer_alive").write_text(now.isoformat(), encoding="utf-8")
        if [f.stat().st_mtime for f in bron] != mt0:
            log("code bijgewerkt → herstart via waakhond")
            m.shutdown()
            return 0
        try:
            if not verbonden:
                if not m.initialize(path=str(TERMINAL), timeout=20000):
                    raise RuntimeError(f"Fusion-terminal niet bereikbaar: {m.last_error()}")
                ti = m.terminal_info()
                if ti is None or Path(ti.path).resolve() != TERMINAL.parent.resolve():
                    m.shutdown()
                    raise RuntimeError(f"verkeerde terminal ({ti.path if ti else '?'}) — niets gelezen")
                verbonden = True
                log(f"gekoppeld aan Fusion ({ti.path})")
            schrijf(lees(m, m.terminal_info(), klok, now))
        except Exception as e:
            log(f"fout: {e!r}")
            schrijf({"tijd_utc": now.isoformat(), "verbonden": False, "alleen_lezen": True, "fout": str(e)[:200]})
            if verbonden:
                m.shutdown()
            verbonden = False
            time.sleep(20)
        time.sleep(10)


if __name__ == "__main__":
    sys.exit(main())
