"""Leerlus van de AI-poot (besluit eigenaar 14-12-2026: "het gratis model moet zichzelf slimmer blijven maken").

Hoe de AI leert — ZONDER zijn eigen grenzen, code of risico te kunnen veranderen:
1. Schaduwscore: ELK uurvoorstel (ook NIETS-uren: de AI geeft dan zijn "voorkeur" + stop/doel) wordt achteraf
   eerlijk nagerekend op M15-koersen: stop eerst geraakt = -1R (bij twijfel in één candle telt de stop),
   doel geraakt = +doel/stop, anders na 48 uur de koers op dat moment; kosten gaan er altijd af.
   Zo krijgt de AI ~20 meetpunten per dag in plaats van 2 echte trades.
2. Reflectie: na elke uitkomst schrijft het model zelf één korte les ("ai_lessen").
3. Werkboek: in het weekend (markt dicht, GPU vrij) bundelt het model zijn lessen + gemeten resultaten tot max
   10 eigen regels. Die gaan in zijn instructie. Elke beslissing onthoudt met welke werkboekversie ze is genomen.
4. Automatisch terugdraaien: presteert een nieuwe versie over ≥30 schaduwmetingen duidelijk slechter dan de vorige,
   dan gaat de vorige terug in gebruik (melding via Telegram). /ai terug doet dat handmatig.
5. Eerlijke meetlat: "expert" pas als vooraf vastgelegd criterium is gehaald (research/prereg_ai_leerlus.md):
   ≥200 schaduwmetingen met vertrouwen ≥ min, gemiddelde R > 0 én t ≥ vereiste t (hypothesenteller). Tot dan ONBEWEZEN.

Taakverdeling (besluit eigenaar 14-12-2026 19:55 "neem de zwakke punten over in Claude, houd de bot samen draaiende"):
- lokaal model (qwen3:8b, gratis): elk uur het besluit;
- Claude (dagelijkse geplande sessie, geen API-kosten): lessen per gemeten besluit + werkboek, via
  data/claude_inbox/claude_advies.json. De bot leest dat bestand in; bij geen Claude-advies (>36 u lessen,
  >8 d werkboek) neemt het lokale model het weer zelf over. Gemeten zwakke punten van qwen3 (14-12): lessen
  herhaalden zich letterlijk en klopten niet bij de casus (verloren SELL → "vermijd BUY"), reden kopieerde de les,
  vertrouwen steeds 0,8-0,9, koersniveaus verkeerd gelezen, rekende de koers in als stopafstand.

Wat in code vast blijft (de AI kan het niet aanpassen): stop 0,25-0,8%, doel 1,5-5x, 2% risico, max posities,
daglimieten, rem. Lessen en werkboek zijn alleen tekst in de prompt.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import timedelta
from pathlib import Path
from statistics import mean, pstdev

from core.timeutil import NY_TZ, iso, parse_iso, utc_now

log = logging.getLogger("cgb.ai.leren")
INBOX = Path(__file__).resolve().parents[1] / "data" / "claude_inbox"
CLAUDE_FILE = "claude_advies.json"

COST_F = 0.32 / 3650          # kosten per trade als fractie van de prijs (zelfde als het onderzoek)
TIMEOUT_H = 48
NEW_COLS = {"voorstel": "TEXT", "sl_v": "REAL", "tp_v": "REAL", "werkboek": "INTEGER", "beeld": "TEXT",
            "schaduw_r": "REAL", "mfe_r": "REAL", "mae_r": "REAL", "uitkomst": "TEXT", "gereflecteerd": "INTEGER",
            "aanleiding": "TEXT", "spiegel_r": "REAL",
            # eigen AI-daghandelpositie (poot AIDAG, besluit eigenaar 16-12-2026 16:22): keuze BUY/SELL/NIETS + wat de
            # code ermee deed (instap / regel … / na 12:00 NY / al gehandeld / geblokkeerd …) — apart meetbaar
            "daghandel": "TEXT", "daghandel_status": "TEXT",
            # eigen grafieknotitie van de AI (eigenaar 16-12-2026 16:46: 'eigen aantekeningen in de chart')
            "notitie": "TEXT",
            # variant: 'AI' (A) of 'AIB' (B) — twee AI-varianten naast elkaar (eigenaar 17-12-2026)
            "variant": "TEXT"}
SCHEMA = [
    """CREATE TABLE IF NOT EXISTS ai_lessen (id INTEGER PRIMARY KEY, ts_utc TEXT, besluit_id INTEGER, r REAL,
       soort TEXT, les TEXT)""",
    """CREATE TABLE IF NOT EXISTS ai_werkboek (versie INTEGER PRIMARY KEY, ts_utc TEXT, regels TEXT, toelichting TEXT,
       status TEXT)""",
]
REFLECT_SYSTEM = """You review ONE of your own earlier hourly gold (XAUUSD) proposals and its measured outcome.
Write ONE short, concrete, reusable lesson for future decisions (what to repeat or avoid, and in which situation).
No generic advice like "be careful". Do not suggest changing risk limits; they are fixed by code.
Reply with ONLY JSON: {"les": "max 160 characters in Dutch", "soort": "instap|filter|timing|richting|niets"}"""
REVIEW_SYSTEM = """You maintain your own workbook of trading rules for hourly gold (XAUUSD) decisions on a demo account.
You get your current rules, your MEASURED shadow results (per confidence level, direction and trend alignment) and
your recent lessons with their outcome in R. Rewrite the workbook: at most 10 short, concrete rules that the
measurements support. Drop rules the numbers contradict. Small samples are noise: prefer fewer, robust rules.
Never include rules about risk size, lot size or stop/target limits; those are fixed by code.
Reply with ONLY JSON: {"regels": ["max 160 characters each, Dutch"], "toelichting": "max 300 characters, Dutch"}"""


def ensure_schema(conn) -> None:
    have = {r[1] for r in conn.execute("PRAGMA table_info(ai_decisions)")}
    for col, typ in NEW_COLS.items():
        if col not in have:
            conn.execute(f"ALTER TABLE ai_decisions ADD COLUMN {col} {typ}")
    for s in SCHEMA:
        conn.execute(s)
    conn.commit()


def proposal(d: dict | None, price: float) -> dict | None:
    """Richting + stop/doel die de AI dit uur zou kiezen (ook als het NIETS werd). Alleen geldige maten tellen."""
    if not d:
        return None
    a = str(d.get("actie", "")).upper()
    side = a if a in ("BUY", "SELL") else str(d.get("voorkeur", "")).upper()
    if side not in ("BUY", "SELL"):
        return None
    try:
        sl, tp = float(d.get("sl_afstand_usd", 0)), float(d.get("tp_afstand_usd", 0))
    except (TypeError, ValueError):
        return None
    if not price or not (0.0025 * price <= sl <= 0.008 * price) or not (1.5 * sl - 0.011 <= tp <= 5 * sl + 0.011):
        return None
    return {"voorstel": side, "sl_v": round(sl, 2), "tp_v": round(tp, 2)}


def score(side: str, entry: float, sl: float, tp: float, ts, bars, now) -> dict | None:
    """Schaduwuitkomst op M15-candles die NA het besluit beginnen. None = nog niet beslist."""
    sign = 1 if side == "BUY" else -1
    end = ts + timedelta(hours=TIMEOUT_H)
    cost_r = COST_F * entry / sl
    mfe = mae = 0.0
    last = None
    for c in bars:
        if c.open_utc < ts:
            continue
        if c.open_utc >= end:
            break
        last = c
        fav = (c.high - entry) if sign > 0 else (entry - c.low)
        adv = (entry - c.low) if sign > 0 else (c.high - entry)
        mfe, mae = max(mfe, fav / sl), max(mae, adv / sl)
        if adv >= sl:
            return {"r": round(-1 - cost_r, 3), "uitkomst": "stop", "mfe": round(mfe, 2), "mae": round(mae, 2)}
        if fav >= tp:
            return {"r": round(tp / sl - cost_r, 3), "uitkomst": "doel", "mfe": round(mfe, 2), "mae": round(mae, 2)}
    if now >= end + timedelta(minutes=15) and last is not None:
        r = sign * (last.close - entry) / sl - cost_r
        return {"r": round(r, 3), "uitkomst": "48u", "mfe": round(mfe, 2), "mae": round(mae, 2)}
    return None


MIRROR = {"BUY": "SELL", "SELL": "BUY"}


def direction_test(conn, gap_hours: float = 4.0) -> dict:
    """Toets of de AI de goede RICHTING kiest: elk besluit naast zijn spiegel (zelfde tijd, stop en doel, andere
    richting). Besluiten die elkaar opvolgen in dezelfde richting (minder dan gap_hours ertussen) zijn geen
    onafhankelijke metingen; ze vormen één cluster en tellen één keer (gemiddelde)."""
    rows = conn.execute("SELECT ts_utc, voorstel, schaduw_r, spiegel_r FROM ai_decisions WHERE schaduw_r IS NOT NULL "
                        "AND spiegel_r IS NOT NULL AND voorstel IN ('BUY','SELL') ORDER BY ts_utc").fetchall()
    clusters, cur, last = [], [], None
    for ts, side, r, m in rows:
        t = parse_iso(ts)
        if cur and (side != cur[-1][0] or (t - last).total_seconds() > gap_hours * 3600):
            clusters.append(cur)
            cur = []
        cur.append((side, r, m))
        last = t
    if cur:
        clusters.append(cur)
    diffs = [mean(r - m for _, r, m in c) for c in clusters]
    out = {"metingen": len(rows), "clusters": len(clusters),
           "ai_r": round(mean(r for _, _, r, _ in rows), 3) if rows else None,
           "spiegel_r": round(mean(m for _, _, _, m in rows), 3) if rows else None,
           "verschil_per_cluster": round(mean(diffs), 3) if diffs else None, "t": round(_t(diffs), 2)}
    if len(clusters) < 10:
        out["oordeel"] = f"te weinig onafhankelijke metingen ({len(clusters)} van min. 10 clusters)"
        out["status"] = "ONBEKEND"
    elif out["t"] <= -2.0:
        out["oordeel"] = "AI kiest aantoonbaar de VERKEERDE richting (omgekeerd deed het beter)"
        out["status"] = "VERKEERD"
    elif out["t"] >= 3.0:
        out["oordeel"] = "AI kiest aantoonbaar de goede richting"
        out["status"] = "GOED"
    else:
        out["oordeel"] = "geen aantoonbaar verschil met omgekeerd: (nog) geen richtingsvoorsprong"
        out["status"] = "GEEN_VOORSPRONG"
    return out


def _t(xs: list[float]) -> float:
    if len(xs) < 2 or pstdev(xs) == 0:
        return 0.0
    return mean(xs) / (pstdev(xs) / len(xs) ** 0.5)


def stats(conn, versie: int | None = None, min_conf: float = 0.0, alleen_uur: bool = False) -> dict:
    q = ("SELECT voorstel, vertrouwen, schaduw_r, beeld FROM ai_decisions WHERE schaduw_r IS NOT NULL"
         + (" AND werkboek = ?" if versie is not None else "")
         + (" AND COALESCE(aanleiding, 'uur') = 'uur'" if alleen_uur else ""))
    rows = conn.execute(q, (versie,) if versie is not None else ()).fetchall()
    rows = [r for r in rows if (r[1] or 0) >= min_conf]
    rs = [r[2] for r in rows]
    out = {"n": len(rs), "gem_r": round(mean(rs), 3) if rs else None,
           "winst_pct": round(100 * sum(x > 0 for x in rs) / len(rs)) if rs else None, "t": round(_t(rs), 2)}
    buckets = {"<0.4": (0, .4), "0.4-0.6": (.4, .6), "0.6-0.8": (.6, .8), ">=0.8": (.8, 9)}
    out["per_vertrouwen"] = {}
    for k, (lo, hi) in buckets.items():
        xs = [r[2] for r in rows if lo <= (r[1] or 0) < hi]
        if xs:
            out["per_vertrouwen"][k] = {"n": len(xs), "gem_r": round(mean(xs), 2)}
    out["per_richting"] = {}
    for s in ("BUY", "SELL"):
        xs = [r[2] for r in rows if r[0] == s]
        if xs:
            out["per_richting"][s] = {"n": len(xs), "gem_r": round(mean(xs), 2)}
    mee, tegen = [], []
    for side, _, r, beeld in rows:
        try:
            trend = json.loads(beeld or "{}").get("trend", {}).get("uur")
        except ValueError:
            trend = None
        if trend in ("BULLISH", "BEARISH"):
            (mee if (trend == "BULLISH") == (side == "BUY") else tegen).append(r)
    if mee:
        out["met_uurtrend"] = {"n": len(mee), "gem_r": round(mean(mee), 2)}
    if tegen:
        out["tegen_uurtrend"] = {"n": len(tegen), "gem_r": round(mean(tegen), 2)}
    if versie is None and not alleen_uur and min_conf == 0.0:
        try:
            out["richtingstoets"] = direction_test(conn)
        except Exception:     # nooit de leerlus laten vallen op de toets
            pass
    return out


# Eigenaar 15-12-2026: de AI moet kopen én verkopen herkennen. Het trendlabel is uit het marktbeeld gehaald; lessen en
# werkboekregels die erop leunden ('X tegen bearish trend faalde', 1 meting) duwden de AI eenzijdig naar SELL.
LABEL_RE = re.compile(r"BEARISH|BULLISH|trendlabel|uur ?/ ?dag|uur- en dagtrend|uur\+dag|mee met trend", re.I)
BOTH_SIDES_RULE = ("Beoordeel ALTIJD kopen én verkopen apart (koop_score/verkoop_score); kies de kant met de sterkste "
                   "concrete reden van NU uit 'kansen' en 'niveaus'.")


def lessons_for_prompt(conn, n: int = 6) -> list[dict]:
    """Recente lessen, Claude-lessen eerst, zonder (bijna-)dubbele tekst."""
    rows = conn.execute("SELECT les, r, soort FROM ai_lessen ORDER BY (soort LIKE 'claude%') DESC, id DESC LIMIT 40").fetchall()
    out, seen = [], []
    for les, r, soort in rows:
        if LABEL_RE.search(les or ""):
            continue                     # gaat over het trendlabel dat sinds 15-12 niet meer in het marktbeeld staat
        words = set(re.sub(r"[^\w\s]", " ", les.lower()).split())
        if any(len(words & w) / max(1, min(len(words), len(w))) >= 0.75 for w in seen):
            continue                     # (bijna) dezelfde les; gezien 14-12: qwen3 herhaalde zich letterlijk
        seen.append(words)
        out.append({"les": les, "uitkomst_r": r, "bron": "claude" if (soort or "").startswith("claude") else "eigen"})
        if len(out) >= n:
            break
    return out


class AILearner:
    def __init__(self, ai, db, tg, cfg: dict | None = None):
        self.ai, self.db, self.tg = ai, db, tg
        self.cfg = cfg or {}
        self._last_score = None
        self._last_import = None
        self.inbox = Path(self.cfg.get("claude_inbox", INBOX))
        ensure_schema(db.conn)

    # ------------------------------------------------------------------ werkboek
    def active(self) -> tuple[int, list[str]]:
        row = self.db.conn.execute("SELECT versie, regels FROM ai_werkboek WHERE status='actief' "
                                   "ORDER BY versie DESC LIMIT 1").fetchone()
        return (row[0], json.loads(row[1])) if row else (0, [])

    def prompt_addition(self) -> str:
        v, rules = self.active()
        rules = [r for r in rules if not LABEL_RE.search(r)] + [BOTH_SIDES_RULE]
        return ("\nYour own workbook v%d (rules you derived from your measured results; hypotheses, the code limits "
                "still apply):\n" % v) + "\n".join(f"- {r}" for r in rules)

    # ------------------------------------------------------------------ 1. schaduwscore
    def score_pending(self, now, m15) -> int:
        if not m15:
            return 0
        key = (now.date(), now.hour, now.minute // 15)
        if key == self._last_score:
            return 0
        self._last_score = key
        rows = self.db.conn.execute("SELECT id, ts_utc, voorstel, prijs, sl_v, tp_v FROM ai_decisions WHERE voorstel "
                                    "IS NOT NULL AND schaduw_r IS NULL AND uitkomst IS NULL").fetchall()
        done = 0
        for i, ts, side, price, sl, tp in rows:
            t0 = parse_iso(ts)
            if not (price and sl and tp):
                continue
            if m15[0].open_utc > t0 + timedelta(minutes=15):   # koersen dekken het begin niet meer
                self.db._x("UPDATE ai_decisions SET uitkomst='te oud' WHERE id=?", (i,))
                continue
            res = score(side, price, sl, tp, t0, m15, now)
            mir = score(MIRROR.get(side, side), price, sl, tp, t0, m15, now)
            if res and mir:
                self.db._x("UPDATE ai_decisions SET schaduw_r=?, uitkomst=?, mfe_r=?, mae_r=?, spiegel_r=? WHERE id=?",
                           (res["r"], res["uitkomst"], res["mfe"], res["mae"], mir["r"], i))
                done += 1
        # spiegel nameten voor oudere metingen zolang de koersen het begin nog dekken
        for i, ts, side, price, sl, tp in self.db.conn.execute(
                "SELECT id, ts_utc, voorstel, prijs, sl_v, tp_v FROM ai_decisions WHERE schaduw_r IS NOT NULL "
                "AND spiegel_r IS NULL AND voorstel IN ('BUY','SELL')").fetchall():
            t0 = parse_iso(ts)
            if price and sl and tp and m15[0].open_utc <= t0 + timedelta(minutes=15):
                mir = score(MIRROR.get(side, side), price, sl, tp, t0, m15, now)
                if mir:
                    self.db._x("UPDATE ai_decisions SET spiegel_r=? WHERE id=?", (mir["r"], i))
        return done

    # ------------------------------------------------------------------ 2. reflectie
    def claude_recent(self, now, kind: str) -> bool:
        last = self.db.get(f"claude_{kind}_laatst")
        limit = timedelta(hours=36) if kind == "lessen" else timedelta(days=8)
        return bool(last) and now - parse_iso(last) < limit

    def maybe_reflect(self, now) -> bool:
        if self.ai._busy or not self.ai.enabled or self.claude_recent(now, "lessen"):
            return False                     # Claude levert de lessen; lokaal alleen als terugval
        day = now.date().isoformat()
        n = self.db.conn.execute("SELECT COUNT(*) FROM ai_lessen WHERE ts_utc >= ?", (day,)).fetchone()[0]
        if n >= self.cfg.get("max_lessen_per_dag", 8):
            return False
        row = self.db.conn.execute(
            "SELECT id, ts_utc, actie, voorstel, vertrouwen, reden, schaduw_r, uitkomst, mfe_r, mae_r, beeld, sl_v, "
            "tp_v, status FROM ai_decisions WHERE schaduw_r IS NOT NULL AND gereflecteerd IS NULL "
            "ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return False
        self.db._x("UPDATE ai_decisions SET gereflecteerd=1 WHERE id=?", (row[0],))
        self.ai._busy = True
        threading.Thread(target=self._reflect, args=(now, row), daemon=True).start()
        return True

    def _reflect(self, now, row) -> None:
        i, ts, actie, side, conf, reden, r, uitk, mfe, mae, beeld, sl, tp, status = row
        try:
            beeld_d = json.loads(beeld or "{}")
        except ValueError:
            beeld_d = {}
        case = {"tijd_ny": beeld_d.get("tijd_ny"), "trend": beeld_d.get("trend"), "prijs": beeld_d.get("prijs"),
                "h1_slot_laatste_12": beeld_d.get("h1_slot_laatste_12"),
                "jouw_besluit": actie, "jouw_richting": side, "vertrouwen": conf, "jouw_reden": reden,
                "stop_usd": sl, "doel_usd": tp, "status_in_bot": status,
                "uitkomst": {"r_na_kosten": r, "hoe": uitk, "max_mee_r": mfe, "max_tegen_r": mae}}
        try:
            body = {"model": self.ai.model, "max_tokens": 600, "system": REFLECT_SYSTEM, "schema": {
                        "type": "object", "required": ["les", "soort"], "properties": {
                            "les": {"type": "string"}, "soort": {"type": "string"}}},
                    "messages": [{"role": "user", "content": json.dumps(case, ensure_ascii=False)}]}
            text = "".join(b.get("text", "") for b in self.ai.post(body).get("content", []) if b.get("type") == "text")
            from strategy.ai_trader import parse_decision
            d = parse_decision(text) or {}
            les = " ".join(str(d.get("les", "")).split())[:160]
            if les:
                self.db._x("INSERT INTO ai_lessen(ts_utc, besluit_id, r, soort, les) VALUES(?,?,?,?,?)",
                           (iso(now), i, r, str(d.get("soort", ""))[:20], les))
        except Exception as e:
            log.info("AI-reflectie mislukt: %s", e)
        finally:
            self.ai._busy = False

    # ------------------------------------------------------------------ 3. werkboek (weekend) + 4. terugdraaien
    def maybe_review(self, now) -> bool:
        ny = now.astimezone(NY_TZ)
        weekend = ny.weekday() == 5 or (ny.weekday() == 6 and ny.hour < 15)
        if not weekend or self.ai._busy or not self.ai.enabled or self.claude_recent(now, "werkboek"):
            return False
        last = self.db.get("ai_werkboek_laatst")
        if last and now - parse_iso(last) < timedelta(days=5):
            return False
        v, _ = self.active()
        since = self.db.conn.execute("SELECT ts_utc FROM ai_werkboek WHERE versie=?", (v,)).fetchone()
        new = self.db.conn.execute("SELECT COUNT(*) FROM ai_decisions WHERE schaduw_r IS NOT NULL AND ts_utc >= ?",
                                   (since[0] if since else "",)).fetchone()[0]
        self.db.set("ai_werkboek_laatst", iso(now))
        if new < self.cfg.get("min_nieuwe_metingen", 15):
            self.tg.send(f"🧠 AI-werkboek: deze week niet bijgewerkt — pas {new} nieuwe metingen "
                         f"(minimaal {self.cfg.get('min_nieuwe_metingen', 15)}; minder is ruis).")
            return False
        self.ai._busy = True
        threading.Thread(target=self._review, args=(now,), daemon=True).start()
        return True

    def _review(self, now) -> None:
        try:
            v, rules = self.active()
            les = self.db.conn.execute("SELECT les, r FROM ai_lessen ORDER BY id DESC LIMIT 40").fetchall()
            payload = {"huidige_regels": rules, "gemeten_alles": stats(self.db.conn),
                       "gemeten_huidige_versie": stats(self.db.conn, v) if v else None,
                       "lessen": [{"les": l, "r": r} for l, r in les]}
            body = {"model": self.ai.model, "max_tokens": 1500, "system": REVIEW_SYSTEM, "schema": {
                        "type": "object", "required": ["regels", "toelichting"], "properties": {
                            "regels": {"type": "array", "items": {"type": "string"}}, "toelichting": {"type": "string"}}},
                    "messages": [{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]}
            text = "".join(b.get("text", "") for b in self.ai.post(body).get("content", []) if b.get("type") == "text")
            from strategy.ai_trader import parse_decision
            d = parse_decision(text) or {}
            new_rules = [" ".join(str(r).split())[:160] for r in (d.get("regels") or []) if str(r).strip()][:10]
            if not new_rules:
                self.tg.send("🧠 AI-werkboek: geen bruikbaar voorstel van het model; huidige versie blijft.")
                return
            self.activate(new_rules, str(d.get("toelichting", ""))[:300], now)
        except Exception as e:
            log.info("AI-werkboek mislukt: %s", e)
        finally:
            self.ai._busy = False

    def activate(self, rules: list[str], why: str, now) -> int:
        self.db._x("UPDATE ai_werkboek SET status='vorig' WHERE status='actief'")
        cur = self.db._x("INSERT INTO ai_werkboek(ts_utc, regels, toelichting, status) VALUES(?,?,?, 'actief')",
                         (iso(now), json.dumps(rules, ensure_ascii=False), why))
        v = cur.lastrowid
        self.tg.send(f"🧠 AI-werkboek v{v} actief ({len(rules)} regels, ONBEWEZEN)\n" + "\n".join(f"• {r}" for r in rules)
                     + (f"\nWaarom: {why}" if why else "") + "\nTerugdraaien: /ai terug")
        return v

    def revert(self, reason: str) -> str:
        rows = self.db.conn.execute("SELECT versie FROM ai_werkboek WHERE status IN ('actief','vorig') "
                                    "ORDER BY versie DESC LIMIT 2").fetchall()
        if len(rows) < 2:
            if rows:
                self.db._x("UPDATE ai_werkboek SET status='teruggedraaid' WHERE versie=?", (rows[0][0],))
                return f"🧠 Werkboek v{rows[0][0]} uitgezet; AI werkt weer zonder eigen regels ({reason})."
            return "🧠 Er is nog geen werkboek."
        cur_v, prev_v = rows[0][0], rows[1][0]
        self.db._x("UPDATE ai_werkboek SET status='teruggedraaid' WHERE versie=?", (cur_v,))
        self.db._x("UPDATE ai_werkboek SET status='actief' WHERE versie=?", (prev_v,))
        return f"🧠 Werkboek v{cur_v} teruggedraaid → v{prev_v} weer actief ({reason})."

    def check_rollback(self) -> str | None:
        v, _ = self.active()
        prev = self.db.conn.execute("SELECT versie FROM ai_werkboek WHERE status='vorig' AND versie < ? "
                                    "ORDER BY versie DESC LIMIT 1", (v,)).fetchone() if v else None
        cur = stats(self.db.conn, v) if v else None
        if not cur or cur["n"] < 30 or cur["gem_r"] is None:
            return None
        base = stats(self.db.conn, prev[0]) if prev else stats(self.db.conn, 0)
        if base["n"] < 30 or base["gem_r"] is None:
            return None
        if cur["gem_r"] < 0 and cur["gem_r"] < base["gem_r"] - 0.25:
            msg = self.revert(f"v{v} {cur['gem_r']:+.2f}R over {cur['n']} metingen vs vorige {base['gem_r']:+.2f}R")
            self.tg.send("⚠️ " + msg)
            return msg
        return None

    # ------------------------------------------------------------------ 5. eerlijke meetlat
    def expert_status(self) -> str:
        try:
            from research.teller import load, required_t
            req = required_t(load()["totaal"])
        except Exception:
            req = 3.57
        s = stats(self.db.conn, min_conf=self.ai.min_conf, alleen_uur=True)   # één meting per uur: geen overlap
        if s["n"] >= 200 and (s["gem_r"] or 0) > 0 and s["t"] >= req:
            return f"criterium GEHAALD (n={s['n']}, {s['gem_r']:+.2f}R, t={s['t']} ≥ {req:.2f}) — eigenaar beslist"
        return f"ONBEWEZEN — criterium: ≥200 metingen, gem. R > 0, t ≥ {req:.2f} (nu n={s['n']}, t={s['t']})"

    # ------------------------------------------------------------------ 6. Claude-advies inlezen
    def import_claude(self, now) -> str | None:
        """Leest data/claude_inbox/claude_advies.json (geschreven door de dagelijkse Claude-sessie).
        Alleen tekst voor de prompt: lessen (per besluit-id) en eventueel een werkboek. Grenzen blijven in code."""
        f = self.inbox / CLAUDE_FILE
        if not f.exists():
            return None
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            self.db.event("WARNING", "CLAUDE_ADVIES", f"onleesbaar: {e}")
            f.replace(f.with_suffix(".fout"))
            return None
        versie = str(d.get("versie", ""))[:40]
        if versie and versie == self.db.get("claude_advies_versie"):
            f.replace(f.with_suffix(".verwerkt"))
            return None
        known = {r[0] for r in self.db.conn.execute("SELECT id FROM ai_decisions")}
        n = 0
        for item in (d.get("lessen") or [])[:30]:
            try:
                bid = int(item.get("besluit_id"))
            except (TypeError, ValueError, AttributeError):
                continue
            les = " ".join(str(item.get("les", "")).split())[:200]
            if bid not in known or not les:
                continue
            r = self.db.conn.execute("SELECT schaduw_r FROM ai_decisions WHERE id=?", (bid,)).fetchone()[0]
            self.db._x("INSERT INTO ai_lessen(ts_utc, besluit_id, r, soort, les) VALUES(?,?,?,?,?)",
                       (iso(now), bid, r, ("claude-" + str(item.get("soort", "")))[:24], les))
            self.db._x("UPDATE ai_decisions SET gereflecteerd=2 WHERE id=?", (bid,))
            n += 1
        if n:
            self.db.set("claude_lessen_laatst", iso(now))
        msg = f"🧠 Claude-advies {versie}: {n} lessen"
        wb = d.get("werkboek")
        if isinstance(wb, dict):
            rules = [" ".join(str(x).split())[:160] for x in (wb.get("regels") or []) if str(x).strip()][:10]
            if rules:
                v = self.activate(rules, ("Claude: " + str(wb.get("toelichting", "")))[:300], now)
                self.db.set("claude_werkboek_laatst", iso(now))
                msg += f", werkboek v{v}"
        self.db.set("claude_advies_versie", versie)
        self.db.event("INFO", "CLAUDE_ADVIES", msg)
        done = f.with_suffix(".verwerkt")
        if done.exists():
            done.unlink()
        f.rename(done)
        if n or "werkboek" in msg:
            self.tg.send(msg + " ingelezen.")
        return msg

    # ------------------------------------------------------------------ engine-haken
    def tick_open(self, now, m15) -> None:
        self.score_pending(now, m15)
        self.check_rollback()
        if self.ai._busy:
            return
        if now.minute >= 10:                      # niet vlak voor/na het besluitmoment (minuut 2) bezig zijn
            self.maybe_reflect(now)

    def tick_any(self, now) -> None:
        if self._last_import is None or now - self._last_import >= timedelta(minutes=5):
            self._last_import = now
            self.import_claude(now)
        self.maybe_review(now)

    def command(self, sub: str) -> str:
        if sub == "terug":
            return self.revert("handmatig via /ai terug")
        if sub == "werkboek":
            rows = self.db.conn.execute("SELECT versie, ts_utc, regels, toelichting, status FROM ai_werkboek "
                                        "ORDER BY versie DESC LIMIT 4").fetchall()
            if not rows:
                return "🧠 Nog geen werkboek. Het eerste komt in het weekend zodra er ≥15 metingen zijn."
            L = []
            for v, ts, regels, why, st in rows:
                s = stats(self.db.conn, v)
                L.append(f"v{v} ({st}, {ts[:10]}) · {s['n']} metingen" + (f" · {s['gem_r']:+.2f}R" if s["n"] else ""))
                if st == "actief":
                    L += [f"  • {r}" for r in json.loads(regels)]
            return "🧠 AI-werkboek\n" + "\n".join(L) + "\nTerugdraaien: /ai terug"
        s = stats(self.db.conn)
        v, rules = self.active()
        les = self.db.conn.execute("SELECT les, r FROM ai_lessen ORDER BY id DESC LIMIT 3").fetchall()
        L = ["🧠 AI-leerlus (schaduwmetingen, na kosten)",
             f"Gemeten: {s['n']}" + (f" · gem. {s['gem_r']:+.2f}R · {s['winst_pct']}% winst · t={s['t']}" if s["n"] else ""),
             "Vertrouwen → resultaat: " + (", ".join(f"{k}: {x['gem_r']:+.2f}R (n={x['n']})"
                                                     for k, x in s["per_vertrouwen"].items()) or "nog geen data"),
             f"Werkboek: v{v} ({len(rules)} regels)" if v else "Werkboek: nog geen (eerste in het weekend)",
             f"Status: {self.expert_status()}",
             "Taakverdeling: besluiten = lokaal model · lessen = " + ("Claude" if self.claude_recent(
                 utc_now(), "lessen") else "lokaal (terugval)")]
        L += [f"Les ({r:+.2f}R): {l}" for l, r in les]
        return "\n".join(L + ["Meer: /ai werkboek · /ai terug"])
