"""Spiegeltest voor de AI-poot: krijgt het model dezelfde markt ondersteboven, draait zijn keuze dan mee?
Regels vooraf: research/prereg_spiegeltest_qwen.md. Plaatst geen orders en wijzigt niets aan de bot: de database wordt
alleen-lezen geopend en in het geheugen gekopieerd.

  python -m research.spiegeltest_qwen --status            toont wat het startslot nog tegenhoudt
  python -m research.spiegeltest_qwen --werkboek 1        start (alleen als het slot open is); hervat vanzelf
"""
from __future__ import annotations

import argparse
import gzip
import json
import logging
import math
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.livefeed import LiveFeed  # noqa: E402
from core.models import Candle  # noqa: E402

DATA = ROOT / "research" / "data"
MOMENTEN = DATA / "spiegel_momenten.json.gz"
EVALUATIE = DATA / "ai_evaluatie_uitslag.json"
KANDIDATEN = (21, 30, 43)
AI_START, AI_NODIG = "2026-12-17T19:33", 100
SPREAD = 0.10


class KopieDB:
    """Kopie in het geheugen; de botdatabase zelf wordt nooit beschreven."""
    def __init__(self, pad: Path, leeg: bool = False):
        bron = sqlite3.connect(f"{pad.resolve().as_uri()}?mode=ro", uri=True, timeout=30)
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        bron.backup(self.conn)
        bron.close()
        if leeg:
            self.conn.execute("DELETE FROM ai_decisions")
            self.conn.execute("DELETE FROM ai_lessen")
            self.conn.commit()

    def get(self, key, default=None):
        r = self.conn.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return json.loads(r[0]) if r else default

    def set(self, key, value):
        self.conn.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value)))

    def _x(self, sql, args=()):
        return self.conn.execute(sql, args)

    def event(self, *a):
        pass


def poort(conn, evaluatie: Path = EVALUATIE) -> list[str]:
    """Wat houdt de start nog tegen? Lege lijst = open."""
    dicht = []
    try:
        klaar = json.loads(evaluatie.read_text(encoding="utf-8")).get("klaar") is True
    except (OSError, ValueError, AttributeError):
        klaar = False
    if not klaar:
        n = conn.execute("SELECT COUNT(*) FROM orders o JOIN trades t ON t.ticket=o.ticket WHERE o.ts_utc>=? AND "
                         "(o.client_id LIKE 'CGB-AI-%' OR o.client_id LIKE 'CGB-AIB-%')", (AI_START,)).fetchone()[0]
        dicht.append(f"AI-evaluatie heeft nog geen vastgelegde uitslag ({n} van {AI_NODIG} trades gesloten)")
    for k in KANDIDATEN:
        r = conn.execute("SELECT status, n_vooruit FROM arena_spelers WHERE id=?", (k,)).fetchone()
        if r is None or r[0] in ("kandidaat", "actief"):
            dicht.append(f"Arena-kandidaat {k} heeft nog geen oordeel ({r[1] if r else '?'} van 30 vooruit-trades)")
    return dicht


def lees_momenten(pad: Path = MOMENTEN) -> list[dict]:
    return json.loads(gzip.decompress(pad.read_bytes()).decode("utf-8"))


def _candles(rijen, p0, spiegel):
    uit = []
    for ts, o, h, l, c in rijen:
        if spiegel:
            o, h, l, c = 2 * p0 - o, 2 * p0 - l, 2 * p0 - h, 2 * p0 - c
        uit.append(Candle(datetime.fromtimestamp(ts, timezone.utc), o, h, l, c))
    return uit


def marktbeeld(m: dict, db, spiegel: bool) -> dict:
    """Zelfde marktbeeld als de bot bouwt, voor de echte of de gespiegelde markt."""
    from strategy.ai_trader import build_snapshot
    now = datetime.fromtimestamp(m["nu"], timezone.utc)
    p0 = m["m1"][-1][4]
    tick = SimpleNamespace(bid=p0 - SPREAD / 2, ask=p0 + SPREAD / 2)
    feed, ticks = LiveFeed(), []
    for ts, o, h, l, c in m["m1"]:
        for k, p in enumerate((o, h, l, c)):
            p = 2 * p0 - p if spiegel else p
            ms = int((ts + (1, 20, 40, 59)[k]) * 1000)
            ticks.append((ms, p - SPREAD / 2, p + SPREAD / 2, ms))
    feed.ingest(ticks)
    tf = {k: _candles(m[k], p0, spiegel) for k in ("m5", "m15", "h1", "d1")}
    snap = build_snapshot(now, tick, tf["h1"], tf["d1"], tf["m15"], {}, db, None, SPREAD, tf["m5"], [], live=feed)
    if spiegel:                       # goudhistorie is zelf scheef: bij een spiegel hoort de historie van de andere kant
        from strategy.situatiefilter import lookup
        k = snap.get("kansen") or {}
        ander = {"koop": k.get("verkoop") or [], "verkoop": k.get("koop") or []}
        b, s = lookup("SELL", ander), lookup("BUY", ander)
        b["situatie"], s["situatie"] = b["situatie"].replace("SELL|", "BUY|"), s["situatie"].replace("BUY|", "SELL|")
        snap["historie_situatie"] = {"BUY": b, "SELL": s}
    snap["richting_dicht"] = []
    return snap


def vraag(ai, snap: dict) -> dict | None:
    """Zelfde aanroep als AITrader._ask, zonder iets vast te leggen of te handelen."""
    from strategy.ai_trader import SYSTEM, balance, parse_decision, scores_of
    body = {"model": ai.model, "max_tokens": ai.cfg.get("max_tokens", 4000), "system": SYSTEM + ai.prompt_extra(),
            "messages": [{"role": "user", "content": json.dumps(
                {k: v for k, v in snap.items() if not k.startswith("_")}, ensure_ascii=False)}]}
    r = ai.post(body)
    dec = parse_decision("".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text"))
    sc = scores_of(dec)
    if not sc:
        return None
    return {"koop": sc["BUY"], "verkoop": sc["SELL"], "actie": str(dec.get("actie")), "voorkeur": balance(dec)["voorkeur"],
            "reden": str(dec.get("reden", ""))[:200], "tokens": (r.get("usage") or {}).get("input_tokens")}


def _t(x):
    n = len(x)
    if n < 2:
        return 0.0
    g = sum(x) / n
    sd = math.sqrt(sum((v - g) ** 2 for v in x) / (n - 1))
    return g / (sd / math.sqrt(n)) if sd > 1e-12 else (0.0 if abs(g) < 1e-12 else math.copysign(99.0, g))


def oordeel(rijen: list[dict]) -> dict:
    """Uitslag volgens de vooraf vastgelegde regels."""
    d = {(r["moment"], r["geheugen"], r["markt"]): r["koop"] - r["verkoop"] for r in rijen if r.get("koop") is not None}
    uit, scheef = {}, {}
    for g in ("huidig", "leeg"):
        ids = [i for i in sorted({k[0] for k in d}) if (i, g, "echt") in d and (i, g, "spiegel") in d]
        b = {i: (d[i, g, "echt"] + d[i, g, "spiegel"]) / 2 for i in ids}
        scheef[g] = b
        n = len(ids)
        if not n:
            uit[g] = {"n": 0, "oordeel": "ONVOLDOENDE"}
            continue
        om = sum(d[i, g, "echt"] * d[i, g, "spiegel"] < -1e-12 for i in ids) / n
        gem, t = sum(b.values()) / n, _t(list(b.values()))
        o = ("ONVOLDOENDE" if n < 50 else "KIJKT NAAR DE MARKT" if om >= .75 and abs(gem) <= .05
             else "KIEST VASTE KANT" if om < .60 or (abs(t) >= 2.58 and abs(gem) > .05) else "TWIJFEL")
        uit[g] = {"n": n, "klapt_om_pct": round(100 * om, 1), "scheefheid": round(gem, 3), "t": round(t, 2),
                  "verkoop_pct_echt": round(100 * sum(d[i, g, "echt"] < 0 for i in ids) / n, 1),
                  "verkoop_pct_spiegel": round(100 * sum(d[i, g, "spiegel"] < 0 for i in ids) / n, 1), "oordeel": o}
    paar = [scheef["huidig"][i] - scheef["leeg"][i] for i in scheef["huidig"] if i in scheef["leeg"]]
    if len(paar) >= 50:
        a, z = abs(uit["huidig"]["scheefheid"]), abs(uit["leeg"]["scheefheid"])
        uit["geheugen_oorzaak"] = bool(a > .05 and z <= a / 2 and abs(_t(paar)) >= 2.58)
        uit["t_geheugen"] = round(_t(paar), 2)
    return uit


def maak_ai(cfg: dict, db, werkboek: int, post=None):
    from strategy.ai_trader import AITrader
    c = {**cfg, "werkboek_versie": werkboek}
    if not db.conn.execute("SELECT 1 FROM ai_werkboek WHERE versie=?", (werkboek,)).fetchone():
        raise SystemExit(f"Werkboek {werkboek} bestaat niet.")
    return AITrader(c, db, SimpleNamespace(send=lambda *a, **k: None), None, post=post)


def draai(momenten, cfg, dbpad: Path, werkboek: int, uitpad: Path, post=None) -> dict:
    dbs = {"huidig": KopieDB(dbpad), "leeg": KopieDB(dbpad, leeg=True)}
    ais = {g: maak_ai(cfg, db, werkboek, post) for g, db in dbs.items()}
    rijen = []
    if uitpad.exists():
        for regel in uitpad.read_text(encoding="utf-8").splitlines():
            try:
                rijen.append(json.loads(regel))
            except ValueError:
                pass                                       # half geschreven regel na afbreken: opnieuw vragen
    gedaan = {(r["moment"], r["geheugen"], r["markt"]) for r in rijen}
    with open(uitpad, "a", encoding="utf-8") as f:
        f.write("\n" if rijen else "")
        for i, m in enumerate(momenten):
            for g in ("huidig", "leeg"):
                for markt in ("echt", "spiegel"):
                    if (i, g, markt) in gedaan:
                        continue
                    a = vraag(ais[g], marktbeeld(m, dbs[g], markt == "spiegel"))
                    r = {"moment": i, "geheugen": g, "markt": markt, **(a or {"koop": None})}
                    rijen.append(r)
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                    f.flush()
            print(f"moment {i + 1}/{len(momenten)}", flush=True)
    return oordeel(rijen)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--status", action="store_true")
    p.add_argument("--werkboek", type=int)
    a = p.parse_args()
    dbpad = ROOT / "data" / "bot.sqlite"
    dicht = poort(KopieDB(dbpad).conn)
    if a.status or dicht or a.werkboek is None:
        print("STARTSLOT DICHT:\n- " + "\n- ".join(dicht) if dicht else "Startslot open. Start met --werkboek 1.")
        return 0 if a.status or not dicht else 2
    logging.disable(logging.INFO)
    cfg = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))["ai_trader"]
    res = draai(lees_momenten(), cfg, dbpad, a.werkboek, DATA / f"spiegeltest_wb{a.werkboek}.jsonl")
    res.update(werkboek=a.werkboek, model=cfg.get("model_lokaal"), klaar_utc=datetime.now(timezone.utc).isoformat())
    (DATA / f"spiegeltest_wb{a.werkboek}_uitslag.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
