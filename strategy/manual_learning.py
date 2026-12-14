"""Leren van handmatige trades van de eigenaar (opdracht 14-12-2026). ALLEEN LEZEN: de bot past handmatige trades
nooit aan en sluit ze nooit (masterprompt: 'handmatige trades mogen niet onbevoegd worden aangepast').

Per handmatige trade wordt vastgelegd: instap, SL/TP, tijd, het ordercommentaar uit MT5, de context op dat moment
(trend uur/dag, sessie, ATR, nieuwssentiment, spread), een momentopname van de tekeningen op de MT5-grafiek
(via het MT5-script CGB_Tekeningen, als dat draait) en de reden die de eigenaar via /trade of /dagboek stuurt.
Na sluiting: resultaat en R (resultaat / afstand tot de eerste SL). Analyse per kenmerk via /handmatig.
Eerlijk: < 30 trades = elk patroon kan toeval zijn; dat staat er altijd bij.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import timedelta
from pathlib import Path

from core.models import BUY
from core.timeutil import NY_TZ, fmt_nl, iso, parse_iso

log = logging.getLogger("cgb.handmatig")
SCHEMA = """CREATE TABLE IF NOT EXISTS manual_trades (ticket INTEGER PRIMARY KEY, side TEXT, volume REAL, entry REAL,
 sl REAL, tp REAL, open_utc TEXT, seen_utc TEXT, comment TEXT, context TEXT, drawings TEXT, note TEXT,
 exit REAL, profit REAL, close_utc TEXT, reason TEXT)"""
REGIME = {1: "BULLISH", -1: "BEARISH"}


def drawings_path(cfg: dict | None = None) -> Path:
    p = (cfg or {}).get("drawings_file")
    if p:
        return Path(p)
    return Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files" / "cgb_tekeningen.json"


def session(ny_hour: int) -> str:
    if 3 <= ny_hour < 8:
        return "Londen"
    if 8 <= ny_hour < 12:
        return "Londen+NY"
    if 12 <= ny_hour < 17:
        return "New York"
    return "Azië"


class ManualTracker:
    def __init__(self, db, tg, cfg: dict | None = None):
        self.db, self.tg = db, tg
        self.dpath = drawings_path(cfg)
        db.conn.execute(SCHEMA)
        db.conn.commit()

    # ------------------------------------------------------------------ context
    def read_drawings(self) -> dict:
        try:
            if not self.dpath.exists():
                return {"status": "geen tekeningenbestand (MT5-script CGB_Tekeningen draait niet)"}
            d = json.loads(self.dpath.read_text(encoding="utf-8", errors="replace"))
            d["leeftijd_s"] = round(time.time() - self.dpath.stat().st_mtime)
            return d
        except Exception as e:
            return {"status": f"tekeningen niet leesbaar: {e!r}"[:120]}

    def context(self, now, entry: float, extra: dict) -> dict:
        ny = now.astimezone(NY_TZ)
        h1 = (self.db.get("regime_H1") or {}).get("regime")
        d1 = (self.db.get("regime_D1") or {}).get("regime")
        c = {"ny_uur": ny.hour, "weekdag": ny.strftime("%a"), "sessie": session(ny.hour),
             "trend_uur": REGIME.get(h1, "onbekend"), "trend_dag": REGIME.get(d1, "onbekend")}
        c.update({k: v for k, v in extra.items() if v is not None})
        return c

    @staticmethod
    def nearest_lines(drawings: dict, entry: float) -> list:
        lines = []
        for o in drawings.get("objecten", []):
            for k in ("prijs1", "prijs2"):
                v = o.get(k)
                if isinstance(v, (int, float)) and v > 0:
                    lines.append((abs(v - entry), round(v - entry, 2), o.get("type"), o.get("tekst", "")))
        return [x[1:] for x in sorted(lines)[:3]]

    # ------------------------------------------------------------------ volgen
    def step(self, now, broker, bot_magic: int, extra_ctx: dict) -> None:
        fn = getattr(broker, "manual_positions", None)
        if fn is None:
            return
        pos = {p.ticket: p for p in fn(bot_magic)}
        known = {r[0]: r for r in self.db.conn.execute(
            "SELECT ticket, sl, tp FROM manual_trades WHERE close_utc IS NULL")}
        for t, p in pos.items():
            if t in known:
                continue
            if self.db.conn.execute("SELECT 1 FROM manual_trades WHERE ticket=?", (t,)).fetchone():
                continue
            dr = self.read_drawings()
            ctx = self.context(now, p.price_open, extra_ctx)
            near = self.nearest_lines(dr, p.price_open)
            if near:
                ctx["dichtstbijzijnde_tekeningen"] = near
            self.db._x("INSERT INTO manual_trades(ticket,side,volume,entry,sl,tp,open_utc,seen_utc,comment,context,drawings)"
                       " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (t, p.side, p.volume, p.price_open, p.sl, p.tp, iso(p.open_utc or now), iso(now),
                        p.comment or "", json.dumps(ctx, ensure_ascii=False), json.dumps(dr, ensure_ascii=False)[:20000]))
            self.db.event("INFO", "HANDMATIG_IN", f"{t} {p.side} {p.volume} @ {p.price_open}")
            sl = f"{p.sl:.2f}" if p.sl else "GEEN"
            tp = f"{p.tp:.2f}" if p.tp else "—"
            self.tg.send(f"👤 Handmatige trade gezien (bot raakt hem niet aan)\n{p.side} {p.volume} @ {p.price_open:.2f}"
                         f" · SL {sl} · TP {tp}\nContext: uur {ctx['trend_uur']}, dag {ctx['trend_dag']}, "
                         f"sessie {ctx['sessie']}" + (f"\nCommentaar MT5: {p.comment}" if p.comment else "")
                         + "\nWaarom deze trade? Stuur /trade <reden>, dan koppel ik hem eraan.")
        for t in [t for t in known if t not in pos]:
            ct = broker.closed_trade(t)
            if ct is None:
                continue
            row = self.db.conn.execute("SELECT entry, sl, side FROM manual_trades WHERE ticket=?", (t,)).fetchone()
            net = ct.profit + ct.commission + ct.swap
            r = self._r(row[0], row[1], row[2], ct.price_close)
            self.db._x("UPDATE manual_trades SET exit=?, profit=?, close_utc=?, reason=? WHERE ticket=?",
                       (ct.price_close, net, iso(ct.close_utc), ct.close_reason, t))
            self.db.event("INFO", "HANDMATIG_UIT", f"{t} {net:+.2f}")
            self.tg.send(f"👤 Handmatige trade gesloten: {ct.side} {ct.volume} @ {ct.price_open:.2f} → {ct.price_close:.2f}"
                         f" · resultaat {net:+.2f}" + (f" ({r:+.2f}R)" if r is not None else "") + f" · {ct.close_reason}")
        for t, p in pos.items():   # SL/TP-wijzigingen bijhouden (eerste SL blijft de R-maat)
            if t in known and (known[t][1] == 0 or known[t][1] is None) and p.sl:
                self.db._x("UPDATE manual_trades SET sl=? WHERE ticket=?", (p.sl, t))

    @staticmethod
    def _r(entry, sl, side, exit_):
        if not sl or not entry or sl == entry:
            return None
        sign = 1 if side == BUY else -1
        return sign * (exit_ - entry) / abs(entry - sl)

    # ------------------------------------------------------------------ notities
    def attach_note(self, note: str, now) -> str:
        row = self.db.conn.execute("SELECT ticket, seen_utc FROM manual_trades WHERE (note IS NULL OR note='') "
                                   "ORDER BY seen_utc DESC LIMIT 1").fetchone()
        if row and now - parse_iso(row[1]) <= timedelta(hours=24):
            self.db._x("UPDATE manual_trades SET note=? WHERE ticket=?", (note[:500], row[0]))
            return f" Gekoppeld aan je handmatige trade {row[0]}."
        return ""

    # ------------------------------------------------------------------ analyse
    def rows(self):
        return self.db.conn.execute("SELECT ticket, side, entry, sl, exit, profit, context, note FROM manual_trades "
                                    "WHERE close_utc IS NOT NULL ORDER BY close_utc").fetchall()

    def report(self) -> str:
        rs = self.rows()
        openn = self.db.conn.execute("SELECT COUNT(*) FROM manual_trades WHERE close_utc IS NULL").fetchone()[0]
        L = ["👤 JOUW HANDMATIGE TRADES (XAUUSD)"]
        if not rs:
            return "\n".join(L + [f"Nog geen gesloten handmatige trades ({openn} open). Zet trades in MT5; de bot legt ze vast."])
        prof = [r[5] or 0 for r in rs]
        wins = sum(1 for x in prof if x > 0)
        L.append(f"{len(rs)} gesloten · {openn} open · winst {wins}/{len(rs)} · totaal {sum(prof):+.2f} · gem {sum(prof) / len(rs):+.2f}")
        groups: dict = {}
        for r in rs:
            c = json.loads(r[6] or "{}")
            trend = c.get("trend_uur", "onbekend")
            mee = ("mee met uurtrend" if (trend == "BULLISH") == (r[1] == BUY) else "tegen uurtrend") if trend in REGIME.values() else "uurtrend onbekend"
            for key in (f"sessie {c.get('sessie', '?')}", f"{r[1]}", mee, f"dagtrend {c.get('trend_dag', '?')}",
                        "met notitie" if r[7] else "zonder notitie"):
                groups.setdefault(key, []).append(r[5] or 0)
        L.append("")
        for k, v in sorted(groups.items(), key=lambda kv: -sum(kv[1])):
            L.append(f"{k}: n {len(v)}, totaal {sum(v):+.2f}, winst {sum(1 for x in v if x > 0)}/{len(v)}")
        if len(rs) < 30:
            L.append(f"\nLet op: {len(rs)} trades is te weinig om patronen te vertrouwen (vanaf ±30 zinvol, ±100 betrouwbaar).")
        return "\n".join(L)

    def summary_line(self) -> str:
        rs = self.rows()
        if not rs:
            return "Handmatig: nog geen gesloten trades."
        prof = [r[5] or 0 for r in rs]
        return f"Handmatig: {len(rs)} trades, totaal {sum(prof):+.2f}, winst {sum(1 for x in prof if x > 0)}/{len(rs)} (/handmatig)"
