"""Deelnemen aan de hoofd-engine (opdracht eigenaar 14-12-2026). Staat standaard UIT (opt-in per deelnemer).

Verstuurt elke 15 minuten nieuwe gegevens naar de hub van de beheerder (tools/hub.py, alleen via Tailscale):
- gesloten bottrades: richting, poot, tijden, resultaat in R en in % van de prijs, sluitreden (GEEN bedragen)
- signalen (BUY/SELL/CLOSE) met reden en afloop; schaduwmetingen G1/W3/R; trendomslagen
- handmatige trades in R/% met context en de eigen notitie (/trade)
- waarschuwingen/fouten uit de bot (zonder getallen van ≥ 6 cijfers, zonder START-regels met loginnummer)
- app-versie, strategie, risico-instellingen in %, brokernaam (uit settings.json), demo ja/nee
NOOIT: wachtwoorden, tokens, secrets.env, accountnummer, saldo/equity/winst in geld, nieuwskoppen.
Deelnemer = anonieme code (data/deelnemer_code). Verwijderen: /deelnemen uit + verzoek aan de beheerder.
Lukt verzenden niet (pc beheerder uit), dan schuift het watermerk niet op: volgende keer opnieuw.
"""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.request
import uuid
from pathlib import Path

log = logging.getLogger("cgb.deelnemen")
try:
    VERSION = (Path(__file__).resolve().parent.parent / "VERSION").read_text(encoding="utf-8").strip()
except OSError:
    VERSION = "onbekend"
BIG_NUMBER = re.compile(r"\d{6,}")


def scrub(text: str) -> str:
    return BIG_NUMBER.sub("#", text or "")[:300]


class Telemetry:
    def __init__(self, cfg: dict, db, root: Path, poster=None):
        self.cfg = cfg.get("deelnemen", {}) or {}
        self.full_cfg, self.db, self.root = cfg, db, root
        self.post = poster or self._http_post
        self.next_send = 0.0
        p = root / "data" / "deelnemer_code"
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(uuid.uuid4().hex[:12], encoding="utf-8")
        self.code = p.read_text(encoding="utf-8").strip()

    # ------------------------------------------------------------------ aan/uit (alleen eigen Telegram-account)
    @property
    def enabled(self) -> bool:
        v = self.db.get("deelnemen_aan")
        return bool(self.cfg.get("enabled", False) if v is None else v) and bool(self.cfg.get("hub_url"))

    def command(self, text: str) -> str:
        parts = text.split()
        if len(parts) > 1 and parts[1] == "aan":
            if not self.cfg.get("hub_url"):
                return "Geen hub-adres ingesteld (settings.json → deelnemen.hub_url). Vraag het adres aan de beheerder."
            self.db.set("deelnemen_aan", True)
            self.db.event("INFO", "DEELNEMEN", "aan (toestemming eigenaar van deze bot)")
            return "✅ Deelnemen AAN. " + self.what()
        if len(parts) > 1 and parts[1] == "uit":
            self.db.set("deelnemen_aan", False)
            self.db.event("INFO", "DEELNEMEN", "uit")
            return ("⏹ Deelnemen UIT. Er wordt niets meer verstuurd. Wil je dat eerder verstuurde gegevens worden "
                    f"verwijderd, geef dan je code {self.code} door aan de beheerder.")
        last = self.db.get("deelnemen_laatst") or {}
        return (f"Deelnemen: {'AAN' if self.enabled else 'UIT'} · code {self.code} · hub {self.cfg.get('hub_url') or '—'}\n"
                f"Laatst verstuurd: {last.get('tijd', '—')} ({last.get('aantal', 0)} regels)\n" + self.what()
                + "\nAan/uit: /deelnemen aan · /deelnemen uit")

    @staticmethod
    def what() -> str:
        return ("Wat wordt gedeeld: trades in R en % (geen bedragen), signalen, schaduwmetingen, trendomslagen, je "
                "handmatige trades met context en notitie, waarschuwingen. Nooit: wachtwoorden, tokens, accountnummer, saldo.")

    # ------------------------------------------------------------------ verzamelen
    def _since(self, db, key: str, default=0):
        return (db.get("deelnemen_wm") or {}).get(key, default)

    def collect(self, db=None) -> tuple[dict, dict]:
        db = db or self.db
        c, wm, recs = db.conn, {}, []

        def take(kind, sql, key_fn, row_fn, wkey, wval_idx=0):
            last = self._since(db, wkey)
            try:
                rows = c.execute(sql, (last,)).fetchall()
            except Exception:
                return
            for r in rows[:500]:
                recs.append({"soort": kind, "sleutel": str(key_fn(r)), "data": row_fn(r)})
            if rows:
                wm[wkey] = rows[:500][-1][wval_idx]

        def bot_trade(r):
            rowid, ticket, side, po, pc, reason, close_utc = r
            o = c.execute("SELECT client_id, sl, ts_utc FROM orders WHERE ticket=?", (ticket,)).fetchone()
            leg = (o[0].split("-")[1] if o and o[0].count("-") >= 2 else None) if o else None
            sign = 1 if side == "BUY" else -1
            dist = abs(po - o[1]) if o and o[1] else None
            return {"richting": side, "poot": leg, "open_utc": o[2] if o else None, "sluit_utc": close_utc,
                    "resultaat_R": round(sign * (pc - po) / dist, 3) if dist else None,
                    "resultaat_pct": round(sign * (pc - po) / po * 100, 4), "sluitreden": reason}
        take("bottrade", "SELECT rowid, ticket, side, price_open, price_close, close_reason, close_utc FROM trades "
             "WHERE rowid > ? ORDER BY rowid", lambda r: r[1], bot_trade, "trades")
        take("signaal", "SELECT id, ts_utc, action, reason, outcome, meta FROM signals WHERE action != 'HOLD' AND id > ? "
             "ORDER BY id", lambda r: r[0],
             lambda r: {"tijd_utc": r[1], "actie": r[2], "reden": scrub(r[3]), "afloop": scrub(r[4]),
                        "poot": (json.loads(r[5] or "{}") or {}).get("leg")}, "signals")
        take("gebeurtenis", "SELECT id, ts_utc, level, kind, message FROM events WHERE id > ? AND "
             "(level IN ('WARNING','WARN','ERROR','CRITICAL') OR kind IN ('REGIME_OMSLAG','LEREN_REM','HANDMATIG_IN','HANDMATIG_UIT'))"
             " AND kind NOT IN ('START') ORDER BY id", lambda r: r[0],
             lambda r: {"tijd_utc": r[1], "niveau": r[2], "soort": r[3], "tekst": scrub(r[4])}, "events")
        for tbl, kind in (("g1w3_shadow", "schaduw_g1w3"), ("r_shadow", "schaduw_r")):
            take(kind, f"SELECT rowid, variant, key, entry_utc, exit_utc, result_r, note FROM {tbl} "
                 "WHERE result_r IS NOT NULL AND rowid > ? ORDER BY rowid", lambda r: f"{r[1]}|{r[2]}",
                 lambda r: {"variant": r[1], "instap_utc": r[3], "uit_utc": r[4], "resultaat_R": round(r[5], 3),
                            "notitie": r[6]}, tbl)

        def manual(r):
            rowid, side, entry, sl, ex, ctx, note, ou, cu, reason = r
            sign = 1 if side == "BUY" else -1
            return {"richting": side, "open_utc": ou, "sluit_utc": cu, "sluitreden": reason,
                    "resultaat_R": round(sign * (ex - entry) / abs(entry - sl), 3) if sl and sl != entry else None,
                    "resultaat_pct": round(sign * (ex - entry) / entry * 100, 4), "context": json.loads(ctx or "{}"),
                    "notitie": scrub(note or "")}
        take("handmatig", "SELECT rowid, side, entry, sl, exit, context, note, open_utc, close_utc, reason FROM manual_trades "
             "WHERE close_utc IS NOT NULL AND rowid > ? ORDER BY rowid", lambda r: r[0], manual, "manual_trades")
        rk = self.full_cfg.get("risk", {})
        head = {"code": self.code, "versie": VERSION, "strategie": self.full_cfg.get("strategy", {}).get("name"),
                "broker": self.full_cfg.get("broker", {}).get("name"), "modus": self.full_cfg.get("mode"),
                "risico_pct": rk.get("risk_per_trade_pct"), "max_posities": rk.get("max_open_positions"),
                "records": recs}
        return head, wm

    # ------------------------------------------------------------------ versturen
    def _http_post(self, url: str, body: bytes) -> dict:
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
                                                              "User-Agent": f"ClaudeGoldBot/{VERSION}"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8") or "{}")

    def step(self, now_s: float | None = None, db=None) -> str:
        """db: eigen verbinding als dit in een aparte draad draait (sqlite-verbindingen zijn per draad)."""
        db = db or self.db
        now_s = now_s or time.time()
        if not self.enabled or now_s < self.next_send:
            return ""
        self.next_send = now_s + self.cfg.get("interval_minutes", 15) * 60
        head, wm = self.collect(db)
        url = self.cfg["hub_url"].rstrip("/") + "/api/upload"
        try:
            resp = self.post(url, json.dumps(head, ensure_ascii=False).encode("utf-8"))
        except Exception as e:
            log.info("Hub niet bereikbaar (%s); volgende keer opnieuw.", type(e).__name__)
            return "niet bereikbaar"
        state = dict(db.get("deelnemen_wm") or {})
        state.update(wm)
        db.set("deelnemen_wm", state)
        db.set("deelnemen_laatst", {"tijd": time.strftime("%d-%m %H:%M"), "aantal": len(head["records"])})
        nv = (resp or {}).get("nieuwste_versie")
        if nv and nv != VERSION and db.get("deelnemen_versie_gemeld") != nv:
            db.set("deelnemen_versie_gemeld", nv)
            return f"update:{nv}:{(resp or {}).get('notities', '')}"
        return f"ok:{len(head['records'])}"
