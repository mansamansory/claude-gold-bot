"""AI-poot "AI": een taalmodel beslist elk uur — standaard GRATIS en lokaal via Ollama (provider "ollama", besluit
eigenaar 14-12-2026 13:55), of Claude via de betaalde Anthropic API (provider "anthropic"). Oorspronkelijk: Claude op basis van een marktbeeld (besluit eigenaar 14-12-2026:
Claude via API, direct demo-orders op het ingestelde risico). ONBEWEZEN — wordt gemeten in /bewijs.

Wat de AI WEL mag: per uur KOPEN / VERKOPEN / NIETS voorstellen, of zijn EIGEN open positie (poot AI) laten sluiten.
Wat de AI NIET kan (afgedwongen in code, niet in de prompt):
- geen instellingen, risico, andere poten of handmatige trades raken; geen live-account (engine: alleen demo);
- elke order gaat door de gewone risicocontrole (2%, lot 0,01-0,12, max 3 posities, daglimiet, nieuws-blackout);
- stop verplicht: 0,25%-0,8% van de prijs; doel 1,5-5 x de stop; vertrouwen < min_vertrouwen → NIETS;
- max ai_trader.max_per_dag instappen per dag, max één AI-positie tegelijk, max max_calls_per_dag API-aanroepen;
- automatische rem: laatste 12 AI-trades samen ≤ -6R of 8 verliezen op rij → AI staat stil (/ai aan = weer aan);
- antwoord dat geen geldige JSON is → NIETS. De API-sleutel staat alleen in config/secrets.env (ANTHROPIC_API_KEY).
"""
from __future__ import annotations

import json
import math
import logging
import re
import threading
import urllib.request
from datetime import timedelta

from core.models import BUY, CLOSE, HOLD, SELL, Signal
from core.timeutil import NY_TZ, iso, parse_iso, to_nl

log = logging.getLogger("cgb.ai")
API_URL = "https://api.anthropic.com/v1/messages"
OLLAMA_URL = "http://127.0.0.1:11434"
SCHEMA = """CREATE TABLE IF NOT EXISTS ai_decisions (id INTEGER PRIMARY KEY, ts_utc TEXT, model TEXT, actie TEXT,
 prijs REAL, sl_afstand REAL, tp_afstand REAL, vertrouwen REAL, reden TEXT, status TEXT, tokens_in INTEGER,
 tokens_out INTEGER)"""
SYSTEM = """You are the AI trading leg of a gold (XAUUSD) bot that trades a DEMO account. Every hour you receive a
market snapshot. Decide one action: BUY, SELL, NIETS (nothing), or SLUIT (close ONLY your own open AI position).
Be selective: NIETS is the right answer most hours. You learn from measured results: the snapshot contains your
own shadow-measured results and recent lessons; use them. Costs are ~0.01% of price per trade; most simple patterns
in gold have no edge after costs, so only trade when the snapshot gives a concrete, explainable reason.
You do NOT calculate prices. Choose a stop size and a target multiple; the code converts them to USD:
stop "klein" = 0.3% of price, "middel" = 0.5%, "groot" = 0.7%; doel_x = target as multiple of the stop (1.5, 2, 3 or 4).
Our test of every timeframe (M5 to D1, gold 2003-2024) showed that short, tight trades mainly pay costs: the code
therefore turns "klein" into "middel" (0.5% minimum) and blocks new AI entries for a while after an AI stop-loss.
Prefer fewer, better-founded trades with room to breathe.
Risk size and all limits are fixed by code.
You may hold several AI positions at once (see "jouw_open_posities", max given by the code). Add a position only on
a strong swing/turn that you can explain; you may also add to win back open losses, but the code decides the size
(all AI positions together never risk more than the cap, so extra positions get SMALLER, never bigger). SLUIT
closes ALL your positions.
If the snapshot contains "aanleiding", either a position has JUST CLOSED (see "net_gesloten") or the live short-term
trend has JUST TURNED (aanleiding says so): actively look for a new entry
right now, based ONLY on the market data in this snapshot and the RULES below (you no longer get the signals of the
other strategy legs or news headlines: they made you jump to conclusions).
NIETS is still the right answer when nothing concrete is there; do not trade just to be in the market.
ALWAYS fill "voorkeur" (the direction you lean to), stop and doel_x, also when actie is NIETS: every hour is
measured afterwards so you can learn which situations and confidence levels really work.
"marktstructuur" gives computed market structure per timeframe (HH/HL = up, LH/LL = down; BOS = break WITH the
trend, CHOCH = first break AGAINST it; sweep = wick through a swing that closed back = liquidity grab; open_fvg =
unfilled gaps; candlekracht.verzwakking = the move is running out of steam). "tijdsprofiel" says how active this
hour usually is and whether day highs/lows often form now. These are context, not guarantees: our own backtests
found no stand-alone edge in SMC rules or candle patterns, so combine them with trend, levels, news and timing.
RULEBOOK (owner 16-12-2026, enforced by the CODE — an entry that breaks a rule is simply not executed):
R1 the stronger score must be >= 0.65 and at least 0.20 above the other side (no coin flips);
R2 at least ONE concrete reason in "kansen" for that direction;
R3 at most 3 open AI positions in the same direction;
R4 at least 30 minutes between two AI entries;
R5 spread at most 0.50 USD;
R6 after -3 R of realised AI result today (UTC day): no new entries until tomorrow;
R7 no position AGAINST your own open AI positions (first close them with SLUIT if you changed your mind);
CHART NOTE (owner 16-12): always fill "notitie" (max 80 characters, Dutch): your own short note for the owner's chart —
what you see now and what you are waiting for (e.g. "daling verliest kracht bij laag gisteren; wacht op breuk"). It is
drawn on the chart next to your decision; no price numbers needed, the code draws your plan's levels itself.
R8 historical check: "historie_situatie" shows how EXACTLY this situation (direction + types of kansen) did in
2003-2019 (n trades, gem_r = average R after costs, t). Prefer the side that history supports; the code may block an
entry whose situation has no historical support (depending on the tested filter mode);
plus the existing ones: a direction closes 1 h after 3 stops in a row (no cooldown after a stop), no entries
around high-impact news, risk per position and in total capped by the code. Work WITHIN these rules: propose an
entry only when they are met, otherwise NIETS (still fill voorkeur + scores, every hour is measured).
BOTH DIRECTIONS (owner's rule): every time, judge the BUY case AND the SELL case separately. Gold goes up as
often as down; you must recognise when it is time to BUY and when it is time to SELL. "kansen" lists the concrete,
code-computed reasons for each side right now (sweeps, structure breaks, reactions at day/previous-day highs and
lows, a move that is running out of steam); "beweging" gives the plain % move over 12 and 24 hours and where the
price sits in today's range. There is NO slow trend label any more: it has no edge (backtest round 14) and made you sell
68 times in a row. Instead "actuele_trend" is computed LIVE from every tick (millisecond timestamps) up to this
moment: per horizon 1m/5m/15m/1u/4u the move now vs then, "kracht" = that move in units of normal movement
(>0.5 = clear), "richting" OP/NEER/VLAK, and summaries "kort" (5-15 min) and "middellang" (1-4 h).
"lopende_candles" are the candles that are STILL FORMING (the h1/m15 lists only contain closed candles). Read the
current trend from these, not from old candles. Knowing the current trend is context, not an edge by itself. Give "koop_score" and "verkoop_score" (0.0-1.0 each, how strong the case is NOW)
with a short reason each. The code trades the side with the higher score, only when that score is high enough.
After 3 stop-losses in a row in one direction, the code closes THAT direction for 4 hours; the other side stays
open ("richting_dicht" tells you which one is closed) — then look especially at the other side.
In "reden" describe THIS hour's situation (levels from "niveaus", kansen, news) — do not copy lessons verbatim.
Lessons marked bron "claude" come from a stronger reviewer model; weigh them above your own.
"vertrouwen" = your probability-like confidence 0.0-1.0 that a trade in your voorkeur direction ends positive.
OWN DAY-TRADE POSITION (owner 16-12-2026, field "daghandel"): next to your normal trades, once per trading day
(18:00 NY to 17:00 NY, Monday-Friday) you may open ONE day-trade position under the DAG rules: fixed 0.01 lot, stop
at EUR 25 loss including costs, no fixed target, the stop trails from +EUR 25 profit at the original distance, closed
at 16:50 NY at the latest, max EUR 25 loss per day, blocked after -EUR 50 cumulative until the owner releases it.
You pick the moment and the direction you find best for the rest of the day; "dagpositie" in the snapshot says
whether it is still available today. It is measured SEPARATELY and does not count toward your normal positions or
limits. The code only executes it before 12:00 NY, when the direction equals your stronger score (koop_score vs
verkoop_score) and R1 and R2 are met. "daghandel": "BUY" or "SELL" to open it now, "NIETS" if there is no clear day
setup (the normal answer on most checks).
Reply with ONLY one JSON object:
{"actie": "BUY|SELL|NIETS|SLUIT", "voorkeur": "BUY|SELL", "koop_score": 0.0-1.0, "koop_reden": "short, Dutch",
 "verkoop_score": 0.0-1.0, "verkoop_reden": "short, Dutch", "stop": "klein|middel|groot", "doel_x": 1.5|2|3|4,
 "vertrouwen": 0.0-1.0, "reden": "max 200 characters in Dutch", "notitie": "max 80 characters in Dutch", "daghandel": "BUY|SELL|NIETS"}"""


# Ollama "structured output": het lokale model MOET alle velden invullen (anders gaf qwen3 alleen {"actie":"NIETS"}
# en viel er niets te meten — gezien op de pc 14-12 13:30Z en 14:02Z).
DECISION_SCHEMA = {"type": "object", "properties": {
    "actie": {"type": "string", "enum": ["BUY", "SELL", "NIETS", "SLUIT"]},
    "voorkeur": {"type": "string", "enum": ["BUY", "SELL"]},
    "stop": {"type": "string", "enum": ["klein", "middel", "groot"]},
    "doel_x": {"type": "number", "enum": [1.5, 2, 3, 4]},
    "koop_score": {"type": "number"}, "koop_reden": {"type": "string"},
    "verkoop_score": {"type": "number"}, "verkoop_reden": {"type": "string"},
    "vertrouwen": {"type": "number"}, "reden": {"type": "string"},
    "daghandel": {"type": "string", "enum": ["BUY", "SELL", "NIETS"]}, "notitie": {"type": "string"}},
    "required": ["actie", "voorkeur", "koop_score", "koop_reden", "verkoop_score", "verkoop_reden", "stop", "doel_x",
                 "vertrouwen", "reden", "daghandel", "notitie"]}
STOP_PCT = {"klein": 0.003, "middel": 0.005, "groot": 0.007}


def normalize(d: dict | None, price: float) -> dict | None:
    """Stopkeuze + doelfactor → dollars (het model rekent zelf niet; gezien op de pc: qwen3 vulde de koers in)."""
    if not d or not price:
        return d
    pct = STOP_PCT.get(str(d.get("stop", "")).lower())
    if pct is None:
        return d
    try:
        x = float(d.get("doel_x", 2))
    except (TypeError, ValueError):
        x = 2.0
    x = min(4.0, max(1.5, x))
    sl = round(pct * price, 2)
    # doel uit de AFGERONDE stop en naar boven afronden: anders viel 1,5× net onder de grens (16,60 < 1,5 × 11,07)
    # en werd een geldig voorstel stil NIETS en niet gemeten (gezien op de pc 15-12: 23× 'niet meetbaar')
    return {**d, "sl_afstand_usd": sl, "tp_afstand_usd": math.ceil(round(sl * x * 100, 6)) / 100}


RULES_DEFAULT = {"min_score": 0.65, "min_verschil": 0.20, "min_kansen": 1, "max_per_richting": 3,
                 "min_minuten_tussen": 30, "max_spread_usd": 0.50, "dagstop_r": 3.0}


def balance(d: dict | None) -> dict | None:
    """Eigenaar 15-12: de AI moet kopen én verkopen herkennen. Met koop_score/verkoop_score kiest de CODE de sterkste
    kant (voorkeur + vertrouwen volgen daaruit); een BUY/SELL-besluit gaat dus nooit tegen de eigen scores in."""
    if not d:
        return d
    try:
        kb, vb = float(d.get("koop_score")), float(d.get("verkoop_score"))
    except (TypeError, ValueError):
        return d                                   # oud antwoordformaat: ongewijzigd
    kb, vb = min(1.0, max(0.0, kb)), min(1.0, max(0.0, vb))
    a = str(d.get("actie", "")).upper()
    side = "BUY" if kb > vb else "SELL" if vb > kb else (a if a in ("BUY", "SELL") else str(d.get("voorkeur", "BUY")).upper())
    out = {**d, "koop_score": kb, "verkoop_score": vb, "voorkeur": side, "vertrouwen": max(kb, vb)}
    if a in ("BUY", "SELL") and a != side:
        out["actie"] = side
        out["reden"] = f"[scores kozen {side}: koop {kb:.2f} / verkoop {vb:.2f}] " + str(d.get("reden", ""))
    return out


def day_choice(d: dict | None) -> str:
    """Veld "daghandel" (eigen AI-daghandelpositie): BUY/SELL, al het andere (ontbrekend, onzin) = NIETS."""
    v = str((d or {}).get("daghandel") or "NIETS").strip().upper()
    return v if v in ("BUY", "SELL") else "NIETS"


def scores_of(d: dict | None) -> dict | None:
    """{'BUY': koop_score, 'SELL': verkoop_score} (0-1) of None als het antwoord geen bruikbare scores heeft."""
    try:
        kb, vb = float((d or {}).get("koop_score")), float((d or {}).get("verkoop_score"))
    except (TypeError, ValueError):
        return None
    return {"BUY": min(1.0, max(0.0, kb)), "SELL": min(1.0, max(0.0, vb))}


def parse_decision(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def validate(d: dict | None, price: float, min_conf: float) -> dict:
    """Code bepaalt wat mag; alles wat niet klopt wordt NIETS."""
    if not d:
        return {"actie": "NIETS", "reden": "geen geldig antwoord"}
    a = str(d.get("actie", "")).upper().replace("NOTHING", "NIETS").replace("CLOSE", "SLUIT")
    reden = str(d.get("reden", ""))[:200]
    try:
        conf = float(d.get("vertrouwen", 0))
        sl, tp = float(d.get("sl_afstand_usd", 0)), float(d.get("tp_afstand_usd", 0))
    except (TypeError, ValueError):
        return {"actie": "NIETS", "reden": "ongeldige getallen"}
    if a == "SLUIT":
        return {"actie": "SLUIT", "reden": reden, "vertrouwen": conf}
    if a not in ("BUY", "SELL"):
        return {"actie": "NIETS", "reden": reden or "geen kans gezien", "vertrouwen": conf}
    if conf < min_conf:
        return {"actie": "NIETS", "reden": f"vertrouwen {conf:.2f} < {min_conf}: {reden}", "vertrouwen": conf}
    if not (0.0025 * price <= sl <= 0.008 * price):
        return {"actie": "NIETS", "reden": f"stop {sl:.2f} buiten 0,25-0,8% van de prijs", "vertrouwen": conf}
    if not (1.5 * sl - 0.011 <= tp <= 5 * sl + 0.011):
        return {"actie": "NIETS", "reden": f"doel {tp:.2f} niet 1,5-5x de stop", "vertrouwen": conf}
    return {"actie": a, "sl": round(sl, 2), "tp": round(tp, 2), "vertrouwen": conf, "reden": reden}


class AITrader:
    leg = "AI"

    def __init__(self, cfg: dict, db, tg, api_key: str | None, post=None, leg: str = "AI", learner=None):
        self.cfg, self.db, self.tg, self.key = cfg or {}, db, tg, api_key or ""
        # Twee AI-varianten naast elkaar op demo (eigenaar 17-12-2026): poot "AI" (= variant A) en poot "AIB" (variant
        # B). Elke variant heeft eigen posities, pauzes en meting; B deelt de leerlus van A (geen dubbel werk).
        self.leg = leg
        self.provider = self.cfg.get("provider", "ollama")
        self.ollama = self.cfg.get("ollama_url", OLLAMA_URL).rstrip("/")
        self.post = post or (self._http_post if self.provider == "anthropic" else self._ollama_post)
        self.model = self.cfg.get("model" if self.provider == "anthropic" else "model_lokaal",
                                  "claude-sonnet-5-5" if self.provider == "anthropic" else "qwen3:8b")
        self._pulling = False
        self.ollama_status = "nog niet gecontroleerd"
        self.min_conf = float(self.cfg.get("min_vertrouwen", 0.6))
        self.pending: dict | None = None
        self._lock = threading.Lock()
        self._busy = False
        self._asked_hour = None
        self._trigger = None            # positie net gesloten → direct opnieuw kijken (besluit eigenaar 15-12-2026)
        self._last_forced = None
        self.day_pick: dict | None = None   # laatste besluit met daghandel BUY/SELL → poot AIDAG (strategy/ai_daghandel.py)
        db.conn.execute(SCHEMA)
        db.conn.commit()
        if learner is not None:
            self.learner = learner
        else:
            from strategy.ai_learning import AILearner
            self.learner = AILearner(self, db, tg, self.cfg.get("leren", {}))

    def _k(self, name: str) -> str:
        """Database-sleutel per variant (A houdt de oude namen)."""
        return name if self.leg == "AI" else f"{name}_{self.leg}"

    def _vsql(self) -> str:
        return "COALESCE(variant,'AI')=?"

    # ------------------------------------------------------------------ werkboek per variant
    def workbook(self) -> tuple[int, list[str]]:
        v = self.cfg.get("werkboek_versie")
        if v:
            row = self.db.conn.execute("SELECT versie, regels FROM ai_werkboek WHERE versie=?", (int(v),)).fetchone()
            if row:
                return row[0], json.loads(row[1])
        return self.learner.active()

    def prompt_extra(self) -> str:
        from strategy.ai_learning import BOTH_SIDES_RULE, LABEL_RE
        v, rules = self.workbook()
        rules = [r for r in rules if not LABEL_RE.search(r)] + list(self.cfg.get("extra_regels") or []) + [BOTH_SIDES_RULE]
        return ("\nYour own workbook v%d (rules you derived from your measured results; hypotheses, the code limits "
                "still apply):\n" % v) + "\n".join(f"- {r}" for r in rules)

    # ------------------------------------------------------------------ aan/uit + rem
    @property
    def enabled(self) -> bool:
        v = self.db.get(self._k("ai_aan"))
        has_engine = bool(self.key) if self.provider == "anthropic" else True
        return has_engine and bool(self.cfg.get("enabled", False) if v is None else v)

    def braked(self) -> bool:
        return bool(self.db.get(f"leren_rem_{self.leg}", False))

    def check_brake(self, results: list[float]) -> None:
        if self.braked() or not results:
            return
        last, streak = results[-12:], 0
        for x in reversed(results):
            if x >= 0:
                break
            streak += 1
        why = (f"laatste 12 AI-trades samen {sum(last):+.1f}R" if len(last) >= 12 and sum(last) <= -6 else
               f"{streak} AI-verliezen op rij" if streak >= 8 else "")
        if why:
            self.db.set(f"leren_rem_{self.leg}", True)
            self.db.event("WARNING", "LEREN_REM", f"{self.leg} AAN {why}")
            self.tg.send(f"⚠️ AUTOMATISCHE REM AI-trader\n{why}\nGeen nieuwe AI-trades. Weer aan: /ai aan")

    def command(self, text: str) -> str:
        parts = text.split()
        if len(parts) > 1 and parts[1] in ("leer", "leren", "werkboek", "terug"):
            return self.learner.command(parts[1])
        if len(parts) > 1 and parts[1] == "aan":
            self.db.set("ai_aan", True)
            self.db.set("leren_rem_AI", False)
            return "🤖 AI-trader AAN (rem gereset)." + (" Let op: nog geen ANTHROPIC_API_KEY (Instellingen)."
                                                       if self.provider == "anthropic" and not self.key else "")
        if len(parts) > 1 and parts[1] == "uit":
            self.db.set("ai_aan", False)
            return "🤖 AI-trader UIT. Lopende AI-positie houdt haar SL/TP."
        if self.provider != "anthropic" and not self._pulling:
            self.ensure_model()
        rows = self.db.conn.execute("SELECT ts_utc, actie, vertrouwen, reden, status FROM ai_decisions ORDER BY id DESC "
                                    "LIMIT 5").fetchall()
        n, tin, tout = self.db.conn.execute("SELECT COUNT(*), COALESCE(SUM(tokens_in),0), COALESCE(SUM(tokens_out),0) "
                                            "FROM ai_decisions").fetchone()
        cost = 0.0 if self.provider != "anthropic" else (tin / 1e6 * self.cfg.get("prijs_in_per_mtok", 2.0)
                                                         + tout / 1e6 * self.cfg.get("prijs_uit_per_mtok", 10.0))
        bron = f"gratis lokaal via Ollama · {self.ollama_status}" if self.provider != "anthropic" else "Claude API (betaald)"
        L = [f"🤖 AI-trader ({self.model}, {bron}): {'AAN' if self.enabled else 'UIT'}" + (" · REM" if self.braked() else "")
             + (" · geen API-sleutel" if self.provider == "anthropic" and not self.key else ""),
             f"Beslissingen: {n} · kosten tot nu toe ${cost:.2f}"]
        L += [f"{ts[5:16].replace('T', ' ')} UTC · {a} ({(v or 0):.2f}) · {s} · {r[:90]}" for ts, a, v, r, s in rows]
        return "\n".join(L + ["Leerlus: /ai leer · /ai werkboek · Aan/uit: /ai aan · /ai uit"])

    # ------------------------------------------------------------------ vragen
    def _http_post(self, body: dict) -> dict:
        body = {k: v for k, v in body.items() if k != "schema"}      # schema is alleen voor Ollama
        req = urllib.request.Request(API_URL, data=json.dumps(body).encode("utf-8"), headers={
            "x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))

    def _ollama_post(self, body: dict) -> dict:
        """Lokaal model via Ollama; zelfde antwoordvorm als de Anthropic API."""
        payload = {"model": self.model, "stream": False, "format": body.get("schema", DECISION_SCHEMA), "think": False,
                   # Ollama knipt standaard alles boven 2.048 tokens weg (gezien 16-12: alle 246 besluiten exact 2.050
                   # tokens → model zag maar een deel van regels en marktbeeld). Groter venster = alles zichtbaar.
                   "options": {"temperature": 0.2, "num_ctx": int(self.cfg.get("num_ctx_lokaal", 12288))},
                   "messages": [{"role": "system", "content": body["system"]}] + body["messages"]}
        req = urllib.request.Request(self.ollama + "/api/chat", data=json.dumps(payload).encode("utf-8"),
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.cfg.get("timeout_lokaal_s", 300)) as r:
            d = json.loads(r.read().decode("utf-8"))
        return {"content": [{"type": "text", "text": d.get("message", {}).get("content", "")}],
                "usage": {"input_tokens": d.get("prompt_eval_count", 0), "output_tokens": d.get("eval_count", 0)}}

    def ensure_model(self, opener=urllib.request.urlopen) -> str:
        """Ollama: draait het, en is het model er? Zo niet: model downloaden (eenmalig, op de achtergrond)."""
        if self.provider == "anthropic":
            return "n.v.t."
        try:
            with opener(self.ollama + "/api/tags", timeout=5) as r:
                names = [m.get("name", "") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
        except Exception:
            self.ollama_status = "Ollama niet bereikbaar — installeer het gratis programma van ollama.com"
            return self.ollama_status
        if any(n == self.model or n.split(":")[0] == self.model and ":" not in self.model for n in names):
            self.ollama_status = "model klaar"
            return self.ollama_status
        status = f"model {self.model} wordt gedownload (eenmalig, enkele GB)"
        if not self._pulling:
            self._pulling = True
            self.ollama_status = status
            self.tg.send(f"🤖 AI-trader: het gratis model {self.model} wordt nu eenmalig gedownload via Ollama. "
                         "Dat kan even duren; daarna begint de AI vanzelf.")

            def pull():
                try:
                    req = urllib.request.Request(self.ollama + "/api/pull", data=json.dumps(
                        {"model": self.model, "stream": False}).encode("utf-8"), headers={"content-type": "application/json"})
                    with opener(req, timeout=3 * 3600) as r:
                        r.read()
                    self.ollama_status = "model klaar"
                    self.tg.send(f"🤖 AI-trader: model {self.model} staat klaar. De AI beslist vanaf het volgende hele uur.")
                except Exception as e:
                    self.ollama_status = f"download mislukt ({type(e).__name__}); volgende uur opnieuw"
                finally:
                    self._pulling = False
            threading.Thread(target=pull, daemon=True).start()
        return status

    def should_ask(self, now) -> bool:
        if not self.enabled or self.braked() or self._busy:
            return False
        if self.loss_paused(now):
            return False                     # verliespauze: niet kijken, niet handelen
        if getattr(self, "_fresh_after_pause", False):
            self._fresh_after_pause = False
            self._trigger = {"ts": now, "poot": "PAUZE", "aanleiding_tekst":
                             "Je komt net uit een verliespauze van 25 minuten. Beoordeel de markt opnieuw en "
                             "onbevooroordeeld, los van je vorige trades; NIETS blijft een goed antwoord."}
        ny = now.astimezone(NY_TZ)
        if ny.weekday() >= 5 or (ny.weekday() == 4 and ny.hour >= 16) or 16 <= ny.hour < 18:
            return False                     # geen nieuwe beslissingen in het weekend / rond de dagpauze
        slot = self._slot(now)
        forced = self._forced_due(now)
        if not forced and (slot == self._asked_hour or (now.minute % self._interval()) < self.cfg.get("minuut", 2)):
            return False
        if self.provider != "anthropic" and self.ensure_model() != "model klaar":
            self._asked_hour = slot                 # dit kwartier niet nogmaals proberen
            return False
        cap = int(self.cfg.get("max_calls_per_dag", 24) or 0)
        if cap <= 0:
            # 0 = zoveel als nodig (eigenaar 16-12-2026 22:51; lokaal model = gratis). Het tempo blijft begrensd door
            # de vaste kijkmomenten en de minimale tijd tussen extra aanroepen, en er loopt er nooit meer dan één tegelijk.
            return True
        day = now.date().isoformat()
        calls = self.db.conn.execute(f"SELECT COUNT(*) FROM ai_decisions WHERE ts_utc >= ? AND {self._vsql()}",
                                     (day, self.leg)).fetchone()[0]
        return calls < cap

    def _interval(self) -> int:
        """Minuten tussen vaste kijkmomenten (besluit eigenaar 15-12-2026: elke 15 minuten; was 60)."""
        return max(5, min(60, int(self.cfg.get("interval_minuten", 60))))

    def _slot(self, now):
        iv = self._interval()
        return now.replace(minute=(now.minute // iv) * iv, second=0, microsecond=0)

    def trigger(self, now, info: dict) -> None:
        """Engine meldt: er is net een positie gesloten → bij de volgende minuut direct een nieuw instapmoment zoeken."""
        self._trigger = {"ts": now, **info}
        mins = int(self.cfg.get("afkoelen_minuten", 0) or 0)
        r = info.get("resultaat_r")
        if mins and info.get("poot") == self.leg and r is not None and r < 0:
            # afkoelen na een AI-verlies (eigenaar 15-12: 'AI minder en langer handelen'); bewaard in de database,
            # zodat een herstart de pauze niet opheft
            self.db.set(self._k("ai_afkoelen_tot"), iso(now + timedelta(minutes=mins)))
        if info.get("poot") in ((self.leg, "AIDAG") if self.leg == "AI" else (self.leg,)) and r is not None:
            self._loss_pause_check(now, float(r))

    def _loss_cfg(self) -> dict:
        return {"aan": True, "minuten": 25, "verlies_r": 2.0, "venster_minuten": 120, "op_rij": 2,
                **(self.cfg.get("verliespauze") or {})}

    def _loss_pause_check(self, now, r: float) -> None:
        """Verliespauze (eigenaar 16-12-2026 22:59): na te veel verlies 25 min niet handelen en niet kijken, daarna
        'uitgerust' opnieuw beginnen. Te veel = ≥ op_rij verliezen achter elkaar, of samen ≥ verlies_r R verlies
        binnen venster_minuten. Bewaard in de database: een herstart heft de pauze niet op."""
        c = self._loss_cfg()
        if not c["aan"]:
            return
        hist = [h for h in (self.db.get(self._k("ai_recente_uitslagen")) or [])
                if now - parse_iso(h[0]) <= timedelta(minutes=int(c["venster_minuten"]))]
        hist.append([iso(now), round(r, 3)])
        streak = 0
        for _, x in reversed(hist):
            if x < 0:
                streak += 1
            else:
                break
        lost = -sum(x for _, x in hist if x < 0)
        if streak >= int(c["op_rij"]) or lost >= float(c["verlies_r"]):
            until = now + timedelta(minutes=int(c["minuten"]))
            self.db.set(self._k("ai_verliespauze_tot"), iso(until))
            self.db.set(self._k("ai_recente_uitslagen"), [])          # schone lei na de pauze
            self._trigger = None
            why = f"{streak} verliezen op rij" if streak >= int(c["op_rij"]) else f"{lost:.1f}R verlies in {c['venster_minuten']} min"
            self.db.event("INFO", "AI_VERLIESPAUZE", f"{why} → pauze tot {to_nl(until).strftime('%H:%M')} NL")
            try:
                self.tg.send(f"🧊 AI-verliespauze: {why}. De AI kijkt en handelt {c['minuten']} min niet "
                             f"(tot {to_nl(until).strftime('%H:%M')}) en begint daarna met een frisse blik.")
            except Exception:
                pass
        else:
            self.db.set(self._k("ai_recente_uitslagen"), hist)

    def loss_paused(self, now) -> bool:
        v = self.db.get(self._k("ai_verliespauze_tot"))
        if not v or not self._loss_cfg()["aan"]:
            return False
        try:
            paused = now < parse_iso(v)
        except (TypeError, ValueError):
            return False
        if not paused and self.db.get(self._k("ai_na_pauze_gemeld")) != v:
            self._fresh_after_pause = True
            self.db.set(self._k("ai_na_pauze_gemeld"), v)
        return paused

    def trend_trigger(self, now, text: str) -> None:
        """Live-feed meldt een omslag van de korte-termijn-trend → bij de volgende minuut direct opnieuw kijken
        (zelfde minimale tussentijd als na een gesloten positie)."""
        if self._trigger is None:
            self._trigger = {"ts": now, "poot": "TREND", "aanleiding_tekst": text}

    def cooling(self, now) -> bool:
        if not int(self.cfg.get("afkoelen_minuten", 0) or 0):
            return False                     # afkoelen uit (eigenaar 16-12 17:10): ook een oude pauze telt niet meer
        v = self.db.get(self._k("ai_afkoelen_tot"))
        if not v:
            return False
        try:
            return now < parse_iso(v)
        except (TypeError, ValueError):
            return False

    def rulebook(self, p: dict, positions, now) -> str | None:
        """Regelboek (eigenaar 16-12-2026: 'scherpere grenzen en regels, puur op de regels'). Geeft de naam van de
        eerste gebroken regel terug, of None. Alleen strenger dan voorheen; instellingen onder ai_trader.regels."""
        r = {**RULES_DEFAULT, **(self.cfg.get("regels") or {})}
        if r.get("aan") is False:            # alleen voor tests van andere onderdelen; op de pc staat het aan
            return None
        side = p["actie"]
        # 16-12 fout gevonden: validate() liet koop_score/verkoop_score weg → R1 blokkeerde ELKE gewone AI-instap.
        # De scores staan (onveranderd uit het antwoord) in p["scores"]; val terug op losse velden (tests/oud formaat).
        sc = p.get("scores") or {}
        kb = sc.get("BUY", p.get("koop_score"))
        vb = sc.get("SELL", p.get("verkoop_score"))
        broken = None if p.get("oefen") else self.score_rules(p, side, kb, vb, r)   # oefenmodus: geen R1/R2
        if broken:
            return broken
        if sum(1 for x in positions if getattr(x, "side", None) == side) >= r["max_per_richting"]:
            return f"R3 (al {r['max_per_richting']} {side})"
        if r.get("geen_tegenpositie", True) and any(getattr(x, "side", side) != side for x in positions):
            return "R7 (tegengestelde AI-positie staat open)"
        last = self.db.conn.execute(f"SELECT MAX(ts_utc) FROM ai_decisions WHERE status='instap' AND {self._vsql()}",
                                    (self.leg,)).fetchone()[0]
        if last and now - parse_iso(last) < timedelta(minutes=r["min_minuten_tussen"]):
            return f"R4 (< {r['min_minuten_tussen']} min na vorige instap)"
        sp = p.get("spread")
        if sp is not None and sp > r["max_spread_usd"]:
            return f"R5 (spread {sp})"
        if self.ai_r_today(now) <= -abs(r["dagstop_r"]):
            return f"R6 (dagstop {-abs(r['dagstop_r'])} R)"
        # R8 historische situatietoets (eigenaar 16-12; research/prereg_ronde24_situatiefilter.md). Modus volgt de
        # ongeziene toets 2020-2024: F1/F2 = filter, 'informatief' = alleen tonen.
        mode = str(r.get("historisch_filter", "informatief"))
        try:
            from strategy.situatiefilter import verdict
            ok, info = verdict(side, p.get("kansen") or {}, mode)
        except Exception:
            ok, info = True, {}
        p["historisch"] = info
        if not ok:
            g = info.get("gem_r")
            return f"R8 (historisch {info.get('situatie', '?')}: n {info.get('n', 0)}, gem {g if g is not None else '—'} R)"
        return None

    def score_rules(self, p: dict, side: str, kb, vb, r: dict | None = None) -> str | None:
        """R1 (sterkste score ≥ min_score én ≥ min_verschil boven de andere kant) en R2 (≥ min_kansen concrete kansen in
        die richting). Gedeeld door het regelboek en de eigen AI-daghandelpositie (AIDAG)."""
        r = r or {**RULES_DEFAULT, **(self.cfg.get("regels") or {})}
        if kb is not None and vb is not None:
            hi, lo = (kb, vb) if side == "BUY" else (vb, kb)
            if hi < r["min_score"] or hi - lo < r["min_verschil"]:
                return f"R1 (score {hi:.2f} vs {lo:.2f})"
        else:
            return "R1 (geen koop/verkoopscore)"
        if (p.get("kansen_n") or {}).get(side, 0) < r["min_kansen"]:
            return "R2 (geen concrete kans)"
        return None

    def take_day_pick(self) -> dict | None:
        """Poot AIDAG: het laatste besluit met daghandel BUY/SELL ophalen (één keer; daarna weg)."""
        p, self.day_pick = self.day_pick, None
        return p

    def set_day_status(self, p: dict, status: str) -> None:
        """Wat de code met de daghandelkeuze deed vastleggen in ai_decisions.daghandel_status (meetbaar)."""
        row = p.get("_row")
        if row:
            self.db._x("UPDATE ai_decisions SET daghandel_status=? WHERE id=?", (status[:120], row))

    def ai_r_today(self, now) -> float:
        """Gerealiseerd resultaat (in R) van gesloten AI-posities op deze UTC-dag."""
        try:
            rows = self.db.conn.execute(
                "SELECT t.side, t.price_open, t.price_close, o.sl FROM trades t JOIN orders o ON o.ticket = t.ticket "
                "WHERE o.client_id LIKE ? AND t.close_utc >= ?", (f"%-{self.leg}-%", now.date().isoformat())).fetchall()
        except Exception:
            return 0.0
        tot = 0.0
        for side, po, pc, sl in rows:
            if sl and po and pc is not None and sl != po:
                tot += (1 if side == "BUY" else -1) * (pc - po) / abs(po - sl)
        return tot

    def direction_closed(self, side: str, now) -> bool:
        """Na N stops op rij in één richting (echt of op papier gemeten) gaat ALLEEN die richting X uur dicht."""
        n = int(self.cfg.get("rem_richting_stops", 3) or 0)
        hours = float(self.cfg.get("rem_richting_uren", 4) or 0)
        if not n or not hours:
            return False
        try:
            rows = self.db.conn.execute(
                "SELECT ts_utc, schaduw_r FROM ai_decisions WHERE actie=? AND schaduw_r IS NOT NULL AND status IN "
                f"('instap','geblokkeerd') AND ts_utc >= ? AND {self._vsql()} ORDER BY id DESC LIMIT ?",
                (side, iso(now - timedelta(hours=hours + 12)), self.leg, n)).fetchall()
        except Exception:
            return False
        if len(rows) < n or any(r[1] > -0.9 for r in rows):
            return False
        try:
            return now < parse_iso(rows[0][0]) + timedelta(hours=hours)
        except (TypeError, ValueError):
            return False

    def closed_directions(self, now) -> list[str]:
        return [s for s in ("BUY", "SELL") if self.direction_closed(s, now)]

    def _forced_due(self, now) -> bool:
        t = self._trigger
        if not t:
            return False
        if now - t["ts"] > timedelta(minutes=30):          # te oud: gewoon wachten op het uurmoment
            self._trigger = None
            return False
        gap = timedelta(minutes=self.cfg.get("min_minuten_tussen_extra", 10))
        return self._last_forced is None or now - self._last_forced >= gap

    def ask_async(self, now, snapshot: dict) -> None:
        if self._forced_due(now):
            t = {k: v for k, v in self._trigger.items() if k != "ts"}
            snapshot["aanleiding"] = t.pop("aanleiding_tekst", None) or "positie net gesloten — zoek direct een nieuw instapmoment"
            snapshot["net_gesloten"] = t
            self._trigger, self._last_forced = None, now
            self._pending_reason = "trendomslag" if t.get("poot") == "TREND" else "na_sluiting"
        else:
            self._asked_hour = self._slot(now)
            # 'uur' = eerste kijkmoment van het uur (telt voor het vooraf vastgelegde criterium, geen overlap);
            # 'kwartier' = extra kijkmomenten (wel gemeten en geleerd, niet in het criterium)
            self._pending_reason = "uur" if self._slot(now).minute == 0 else "kwartier"
        try:
            snapshot["richting_dicht"] = self.closed_directions(now)
        except Exception:
            log.warning("AI: richtingsrem niet te bepalen", exc_info=True)
        self._busy = True
        threading.Thread(target=self._ask, args=(now, snapshot), daemon=True).start()

    def _ask(self, now, snapshot: dict) -> None:
        price = snapshot.get("prijs", {}).get("mid") or 0
        try:
            body = {"model": self.model, "max_tokens": self.cfg.get("max_tokens", 4000),
                    "system": SYSTEM + self.prompt_extra(),
                    "messages": [{"role": "user", "content": json.dumps(
                        {k: v for k, v in snapshot.items() if not k.startswith("_")}, ensure_ascii=False)}]}
            resp = self.post(body)
            text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
            use = resp.get("usage", {})
            dec = parse_decision(text)
            if dec and self.cfg.get("min_stop") == "middel" and str(dec.get("stop", "")).lower() == "klein":
                dec = {**dec, "stop": "middel"}          # korte, krappe trades betalen vooral kosten (ronde 19)
            raw = normalize(balance(dec), price)
            oefen = False
            if self.cfg.get("oefenmodus") and raw and str(raw.get("actie", "")).upper() in ("NIETS", "") \
                    and str(raw.get("voorkeur", "")).upper() in ("BUY", "SELL"):
                # Oefenmodus (eigenaar 17-12-2026 20:33: 'laat hem gewoon weer oefenen met trades plaatsen zoals van
                # tevoren, live op de demo'): de richting waar de AI naar neigt wordt een oefentrade, met zijn eigen stop
                # en doel. Vertrouwen/stop/doel-controles, R3-R7, max 1 positie, pauzes en risico blijven gelden.
                raw = {**raw, "actie": str(raw["voorkeur"]).upper()}
                oefen = True
            d = validate(raw, price, self.min_conf)
            if oefen and d.get("actie") in ("BUY", "SELL"):
                d = {**d, "oefen": True, "reden": ("[oefen] " + str(d.get("reden", "")))[:200]}
            from strategy.ai_learning import proposal
            if raw and proposal(raw, price) is None:
                log.info("AI-voorstel niet meetbaar: %s", json.dumps({k: raw.get(k) for k in (
                    "actie", "voorkeur", "sl_afstand_usd", "tp_afstand_usd", "vertrouwen")}))
            with self._lock:
                kn = snapshot.get("kansen") or {}
                dag = day_choice(dec)
                if dag == "NIETS" and self.cfg.get("oefenmodus") and self.leg == "AI" and raw \
                        and str(raw.get("voorkeur", "")).upper() in ("BUY", "SELL"):
                    # Fout gevonden 24-12 (evaluatie): het lokale model koos sinds 16-12 bij 1541 van 1541 checks
                    # 'daghandel: NIETS', dus AIDAG handelde nooit — terwijl op demo alle poten moeten oefenen
                    # (eigenaar 17-12 20:36; herstel akkoord eigenaar 24-12 16:14). In oefenmodus wordt zijn voorkeur
                    # de daghandelkeuze. De AIDAG-poot dwingt verder alles af: max 1 per handelsdag, alleen vóór
                    # laatste_instap_ny, richting = sterkste score + R1/R2, €25-stop, blokkade na −€50.
                    dag = str(raw["voorkeur"]).upper()
                self.pending = {**d, "ts": now, "prijs": price, "kansen": kn, "daghandel": dag,
                                "notitie": str((dec or {}).get("notitie", "") or "")[:80],
                                "scores": scores_of(raw), "kansen_n": {"BUY": len(kn.get("koop") or []),
                                "SELL": len(kn.get("verkoop") or [])}, "spread": snapshot.get("spread"), "tokens": (use.get("input_tokens", 0), use.get("output_tokens", 0)),
                                "voorstel": proposal(raw, price), "werkboek": self.workbook()[0],
                                "aanleiding": getattr(self, "_pending_reason", "uur"),
                                "beeld": _compact(snapshot)}
        except Exception as e:
            log.info("AI-aanroep mislukt: %s", e)
            with self._lock:
                self.pending = {"actie": "NIETS", "reden": f"API-fout {type(e).__name__}", "ts": now, "prijs": price,
                                "tokens": (0, 0), "daghandel": "NIETS"}
        finally:
            self._busy = False

    def _record(self, p: dict, status: str) -> None:
        v = p.get("voorstel") or {}
        cur = self.db._x("INSERT INTO ai_decisions(ts_utc, model, actie, prijs, sl_afstand, tp_afstand, vertrouwen, "
                         "reden, status, tokens_in, tokens_out, voorstel, sl_v, tp_v, werkboek, beeld, aanleiding, daghandel, "
                         "notitie, variant) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (iso(p["ts"]), self.model, p["actie"], p.get("prijs"), p.get("sl"), p.get("tp"),
                          p.get("vertrouwen"), p.get("reden", ""), status, *p.get("tokens", (0, 0)), v.get("voorstel"),
                          v.get("sl_v"), v.get("tp_v"), p.get("werkboek"), p.get("beeld"), p.get("aanleiding", "uur"),
                          p.get("daghandel") or "NIETS", p.get("notitie") or "", self.leg))
        p["_row"] = getattr(cur, "lastrowid", None)

    def mark_blocked(self) -> None:
        """Instap door de risicocontrole tegengehouden (marge, daglimiet, nieuws …): geen echte instap."""
        self.db._x("UPDATE ai_decisions SET status='geblokkeerd' WHERE id=(SELECT MAX(id) FROM ai_decisions "
                   f"WHERE status='instap' AND {self._vsql()})", (self.leg,))

    # ------------------------------------------------------------------ beslissen (in de engine-lus)
    def evaluate(self, m1, position=None) -> Signal:
        """position: None, één Position of een lijst open AI-posities (max ai_trader.max_posities)."""
        positions = [] if position is None else (list(position) if isinstance(position, (list, tuple)) else [position])
        position = positions[0] if positions else None
        if not m1:
            return Signal(HOLD, "Geen candles", meta={"leg": self.leg})
        bar = m1[-1]
        with self._lock:
            p, self.pending = self.pending, None
        if p is None:
            return Signal(HOLD, "AI: geen nieuwe beslissing", bar.open_utc, meta={"leg": self.leg})
        if bar.open_utc + timedelta(minutes=1) - p["ts"] > timedelta(minutes=10):
            self._record(p, "verlopen")
            if p.get("daghandel") in ("BUY", "SELL"):
                self.set_day_status(p, "verlopen")
            return Signal(HOLD, "AI: beslissing te oud", bar.open_utc, meta={"leg": self.leg})
        # eigen daghandelpositie (AIDAG): los van alles hieronder (max_posities, afkoelen, R3/R4/R7 …); de poot AIDAG
        # haalt hem in dezelfde minuut op. _record hieronder zet p["_row"] voor de meting.
        self.day_pick = p if p.get("daghandel") in ("BUY", "SELL") and self.leg == "AI" else None
        if p["actie"] == "SLUIT":
            self._record(p, "sluiten" if position is not None else "niets te sluiten")
            if position is not None:
                return Signal(CLOSE, f"AI: {p.get('reden', '')}", bar.open_utc, meta={"leg": self.leg})
            return Signal(HOLD, "AI: niets te sluiten", bar.open_utc, meta={"leg": self.leg})
        if p["actie"] not in ("BUY", "SELL"):
            self._record(p, "niets")
            return Signal(HOLD, f"AI: {p.get('reden', '')[:80]}", bar.open_utc, meta={"leg": self.leg})
        max_pos = int(self.cfg.get("max_posities", 1))
        if len(positions) >= max_pos:
            self._record(p, "al een AI-positie" if max_pos == 1 else f"max {max_pos} AI-posities")
            return Signal(HOLD, f"AI: al {len(positions)} positie(s) open (max {max_pos})", bar.open_utc, meta={"leg": self.leg})
        if self.loss_paused(bar.open_utc + timedelta(minutes=1)):
            self._record(p, "verliespauze")
            return Signal(HOLD, "AI: verliespauze na te veel verlies", bar.open_utc, meta={"leg": self.leg})
        if self.cooling(bar.open_utc + timedelta(minutes=1)):
            self._record(p, "afkoelen na stop")
            return Signal(HOLD, "AI: afkoelperiode na een stop", bar.open_utc, meta={"leg": self.leg})
        if self.direction_closed(p["actie"], bar.open_utc + timedelta(minutes=1)):
            self._record(p, f"richting {p['actie']} dicht na stops")
            return Signal(HOLD, f"AI: {p['actie']} 4 uur dicht na 3 stops op rij", bar.open_utc, meta={"leg": self.leg})
        broken = self.rulebook(p, positions, bar.open_utc + timedelta(minutes=1))
        if broken:
            self._record(p, f"regel {broken}")
            return Signal(HOLD, f"AI: regel {broken}", bar.open_utc, meta={"leg": self.leg})
        day = bar.open_utc.date().isoformat()
        # telt ECHTE AI-orders van vandaag (verzonden, niet afgewezen); geblokkeerde voorstellen tellen nooit mee
        n = self.db.conn.execute("SELECT COUNT(*) FROM orders WHERE client_id LIKE ? AND ts_utc >= ? AND "
                                 "status IN ('PENDING','FILLED','UNKNOWN')", (f"CGB-{self.leg}-%", day)).fetchone()[0]
        limit = self.cfg.get("max_per_dag", 2)          # 0/None = onbeperkt (besluit eigenaar 15-12-2026)
        if limit and n >= limit:
            self._record(p, "daglimiet AI")
            return Signal(HOLD, "AI: max instappen vandaag bereikt", bar.open_utc, meta={"leg": self.leg})
        e = bar.close
        if abs(e - p["prijs"]) > 0.25 * p["sl"]:
            self._record(p, "koers weggelopen")
            return Signal(HOLD, "AI: koers te ver weggelopen", bar.open_utc, meta={"leg": self.leg})
        h = p.get("historisch") or {}
        if h.get("n"):
            p["reden"] = f"{p.get('reden', '')} [historisch: n {h['n']}, gem {h.get('gem_r')} R]"
        self._record(p, "instap")
        reason = f"AI (ONBEWEZEN, vertrouwen {p['vertrouwen']:.2f}): {p.get('reden', '')}"
        if p["actie"] == BUY:
            return Signal(BUY, reason, bar.open_utc, e, round(e - p["sl"], 2), round(e + p["tp"], 2), {"leg": self.leg, "vertrouwen": p.get("vertrouwen")})
        return Signal(SELL, reason, bar.open_utc, e, round(e + p["sl"], 2), round(e - p["tp"], 2), {"leg": self.leg, "vertrouwen": p.get("vertrouwen")})


def _structure(m5, m15, h1) -> dict:
    try:
        from strategy.marktstructuur import summary
        return summary(m5, m15, h1)
    except Exception:
        log.warning("AI-marktbeeld: marktstructuur mislukt", exc_info=True)
        return {}


_TP_CACHE = {}


def time_profile(now) -> dict:
    """Wat zegt 12 jaar geschiedenis over DIT uur? (research/tijdprofiel.py, beschrijvend, 2015-2026)."""
    from pathlib import Path
    if "d" not in _TP_CACHE:
        f = Path(__file__).resolve().parents[1] / "research" / "data" / "tijdprofiel.json"
        try:
            _TP_CACHE["d"] = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _TP_CACHE["d"] = None
    d = _TP_CACHE["d"]
    if not d:
        return {}
    prof = d["2015_2026"]["per_ny_uur"]
    hr = now.astimezone(NY_TZ).hour
    cur = prof.get(str(hr), {})
    avg = sum(v["gem_range_pct"] for v in prof.values()) / max(1, len(prof))
    nxt = []
    for k in range(1, 7):                         # komende 6 uur: welke uren zijn 'druk'?
        h = (hr + k) % 24
        v = prof.get(str(h), {})
        if v and v["gem_range_pct"] >= 1.5 * avg:
            nxt.append({"over_uur": k, "ny_uur": h, "beweging_x_gem": round(v["gem_range_pct"] / avg, 1)})
    return {"ny_uur": hr, "beweging_x_gemiddeld": round(cur.get("gem_range_pct", 0) / avg, 2) if avg else None,
            "kans_dagtop_dit_uur": cur.get("dagtop_kans"), "kans_dagbodem_dit_uur": cur.get("dagbodem_kans"),
            "drukke_uren_straks": nxt,
            "uitleg": "NY 08-11 u (NL 14-17 u) beweegt goud ~2x gemiddeld en vormt vaak dagtop/-bodem; "
                      "NFP/CPI-dagen 08:30 NY: 1,6-2x zoveel beweging."}


def _levels(h1, tick) -> dict:
    """Uitgerekende niveaus, zodat het model geen koersen hoeft af te lezen (gezien 14-12: qwen3 noemde $3690 bij $3700)."""
    if not h1 or not tick:
        return {}
    mid = (tick.bid + tick.ask) / 2
    last = h1[-1].open_utc.date()
    today = [c for c in h1 if c.open_utc.date() == last]
    prev = [c for c in h1 if c.open_utc.date() < last]
    prev_day = [c for c in prev if c.open_utc.date() == prev[-1].open_utc.date()] if prev else []
    d24 = h1[-24:]
    out = {"nu": round(mid, 2)}
    for name, cs in (("vandaag", today), ("vorige_dag", prev_day), ("laatste_24u", d24)):
        if cs:
            hi, lo = max(c.high for c in cs), min(c.low for c in cs)
            if name != "vorige_dag":      # lopend uur zit niet in de afgeronde H1-candles (fout 18-12: negatieve afstanden)
                hi, lo = max(hi, mid), min(lo, mid)
            out[name] = {"hoog": round(hi, 2), "laag": round(lo, 2), "nu_onder_hoog_usd": round(hi - mid, 2),
                         "nu_boven_laag_usd": round(mid - lo, 2)}
    return out


def _movement(h1, tick) -> dict:
    """Neutrale feiten over de beweging (geen richtingslabel)."""
    if not h1 or len(h1) < 25:
        return {}
    now = (tick.bid + tick.ask) / 2 if tick else h1[-1].close
    last = h1[-1].open_utc.date()
    today = [c for c in h1 if c.open_utc.date() == last]
    # lopend uur zit niet in de afgeronde H1-candles: koers meenemen, anders positie < 0 of > 1 (fout gezien 18-12-2026)
    hi, lo = max(max(c.high for c in today), now), min(min(c.low for c in today), now)
    return {"pct_12u": round((now / h1[-13].close - 1) * 100, 2), "pct_24u": round((now / h1[-25].close - 1) * 100, 2),
            "positie_in_dagrange": round((now - lo) / (hi - lo), 2) if hi > lo else None}


def opportunities(struct: dict, levels: dict, move: dict) -> dict:
    """Concrete koop- en verkoopredenen, gespiegeld uitgerekend (eigenaar 15-12: kopen én verkopen herkennen).
    Context, geen bewezen voorsprong: de AI weegt ze, de code telt niets op."""
    koop, verkoop = [], []
    for tf in ("m15", "h1"):
        st = struct.get(tf) or {}
        sw, br = st.get("sweep"), st.get("breuk")
        if sw == "SWEEP_BODEM":
            koop.append(f"{tf}: sweep onder de bodem, terug gesloten")
        elif sw == "SWEEP_TOP":
            verkoop.append(f"{tf}: sweep boven de top, terug gesloten")
        if br in ("CHOCH_OP", "BOS_OP"):
            koop.append(f"{tf}: {br.replace('_', ' ').lower()} (breuk omhoog)")
        elif br in ("CHOCH_NEER", "BOS_NEER"):
            verkoop.append(f"{tf}: {br.replace('_', ' ').lower()} (breuk omlaag)")
        ck = st.get("candlekracht") or {}
        if ck.get("verzwakking") and ck.get("richting") == "NEER":
            koop.append(f"{tf}: daling verliest kracht")
        elif ck.get("verzwakking") and ck.get("richting") == "OP":
            verkoop.append(f"{tf}: stijging verliest kracht")
    st = struct.get("h1") or {}
    if st.get("structuur") == "OP":
        koop.append("h1: hogere toppen en bodems")
    elif st.get("structuur") == "NEER":
        verkoop.append("h1: lagere toppen en bodems")
    nu = levels.get("nu") or 0
    for name in ("vandaag", "vorige_dag"):
        lv = levels.get(name) or {}
        if nu and lv and lv.get("nu_boven_laag_usd") is not None and lv["nu_boven_laag_usd"] <= 0.0015 * nu:
            koop.append(f"bij de laag van {name.replace('_', ' ')} ({lv['laag']})")
        if nu and lv and lv.get("nu_onder_hoog_usd") is not None and lv["nu_onder_hoog_usd"] <= 0.0015 * nu:
            verkoop.append(f"bij de top van {name.replace('_', ' ')} ({lv['hoog']})")
    p12 = move.get("pct_12u")
    if p12 is not None and p12 >= 0.5:
        koop.append(f"12 uur +{p12}% (momentum omhoog)")
        verkoop.append(f"12 uur +{p12}% (mogelijk overstrekt)")
    elif p12 is not None and p12 <= -0.5:
        verkoop.append(f"12 uur {p12}% (momentum omlaag)")
        koop.append(f"12 uur {p12}% (mogelijk overstrekt)")
    return {"koop": koop, "verkoop": verkoop}


def _compact(snap: dict) -> str:
    """Klein deel van het marktbeeld bewaren voor de latere reflectie."""
    h1 = snap.get("h1_laatste_48") or []
    return json.dumps({"tijd_ny": snap.get("tijd_ny"), "trend": snap.get("trend") or snap.get("_trend_intern"),
                       "kansen": snap.get("kansen"), "beweging": snap.get("beweging"), "prijs": snap.get("prijs", {}).get("mid"),
                       "h1_slot_laatste_12": [c[-1] for c in h1[-12:]]}, ensure_ascii=False)


def build_snapshot(now, tick, h1, d1, m15, positions_by_leg, db, news=None, spread=None, m5=None, ai_open=None,
                   live=None) -> dict:
    if ai_open is None and positions_by_leg.get("AI") is not None:
        ai_open = [positions_by_leg["AI"]]
    """Marktbeeld voor de AI (geen accountgegevens, geen geheimen)."""
    ny = now.astimezone(NY_TZ)
    rg = {k: (db.get(f"regime_{k}") or {}).get("regime") for k in ("H1", "D1")}
    name = {1: "BULLISH", -1: "BEARISH", None: "onbekend"}
    snap = {"tijd_utc": iso(now), "tijd_ny": ny.strftime("%a %Y-%m-%d %H:%M"),
            "prijs": {"bid": tick.bid, "ask": tick.ask, "mid": round((tick.bid + tick.ask) / 2, 2)} if tick else {},
            "spread": spread,
            "_trend_intern": {"uur": name[rg["H1"]], "dag": name[rg["D1"]]},   # alleen voor de leerlus, niet naar het model
            "beweging": _movement(h1, tick),
            "niveaus": _levels(h1, tick),
            "tijdsprofiel": time_profile(now),
            "marktstructuur": _structure(m5, m15, h1),
            "h1_laatste_48": [[c.open_utc.strftime("%m-%d %H"), round(c.open, 2), round(c.high, 2), round(c.low, 2),
                               round(c.close, 2)] for c in h1[-48:]],
            "d1_slot_laatste_30": [round(c.close, 2) for c in d1[-30:]],
            "m15_laatste_16": [[round(c.open, 2), round(c.high, 2), round(c.low, 2), round(c.close, 2)] for c in m15[-16:]],
            "jouw_open_posities": [{"richting": p.side, "instap": p.price_open, "sl": p.sl, "tp": p.tp,
                                    "open_resultaat_usd": round(p.profit, 2)} for p in (ai_open or [])]}
    if news is not None:
        try:
            s = news.snapshot()
            # eigenaar 16-12: geen nieuwskoppen meer (leidden tot onnodige conclusies); alleen de vaste agenda
            evs = [ev for ev in s.events if now - timedelta(hours=1) <= ev.time_utc <= now + timedelta(hours=24)
                   and ev.impact in ("High", "Medium")]
            evs.sort(key=lambda ev: (ev.impact != "High", ev.time_utc))
            snap["agenda_24u"] = [{"tijd_utc": iso(ev.time_utc), "land": ev.country, "titel": ev.title,
                                   "impact": ev.impact, "verwacht": ev.forecast, "vorige": ev.previous}
                                  for ev in sorted(evs[:12], key=lambda ev: ev.time_utc)]
        except Exception:
            log.warning("AI-marktbeeld: nieuws/agenda niet beschikbaar", exc_info=True)
    if live is not None:
        try:   # eigenaar 15-12 20:37: uit ELKE tick (ms) berekend, inclusief de nog lopende candles
            snap["actuele_trend"] = live.trend(m5)
            snap["lopende_candles"] = {tf: live.forming(tf) for tf in ("M5", "M15", "H1")}
        except Exception:
            log.warning("AI-marktbeeld: live-trend niet beschikbaar", exc_info=True)
    snap["kansen"] = opportunities(snap.get("marktstructuur") or {}, snap.get("niveaus") or {}, snap.get("beweging") or {})
    try:   # eigenaar 16-12: hoe deed precies deze situatie het historisch (2003-2019, stop 0,5% doel 2x, na kosten)?
        from strategy.situatiefilter import lookup
        snap["historie_situatie"] = {sd: lookup(sd, snap["kansen"]) for sd in ("BUY", "SELL")}
    except Exception:
        log.warning("AI-marktbeeld: situatietabel niet beschikbaar", exc_info=True)
    rows = db.conn.execute("SELECT ts_utc, actie, reden, status FROM ai_decisions WHERE actie IN ('BUY','SELL') "
                           "ORDER BY id DESC LIMIT 5").fetchall()
    snap["jouw_laatste_instappen"] = [{"tijd": r[0][:16], "actie": r[1], "status": r[3]} for r in rows]
    # eigenaar 16-12-2026: de AI krijgt GEEN signalen van de andere poten meer — puur marktdata + regelboek.
    try:
        from strategy.ai_learning import ensure_schema, stats
        ensure_schema(db.conn)
        from strategy.ai_learning import lessons_for_prompt
        snap["jouw_gemeten_resultaten"] = stats(db.conn)
        snap["lessen"] = lessons_for_prompt(db.conn)
    except Exception:
        log.warning("AI-marktbeeld: lessen/metingen niet beschikbaar", exc_info=True)
    return snap
