"""Bewijsrapport (/bewijs en weekrapport): wat zeggen de ECHTE demotrades tot nu toe?

Per poot (G1, W3, R) en voor de handmatige trades van de eigenaar: aantal, gemiddeld resultaat in R (R = resultaat /
afstand tot de eerste stop), t-waarde, en hoeveel trades er nodig zijn om een voordeel van 0,1R per trade aan te
tonen (t ≥ 2). Daarnaast de schaduwmetingen van de leerlus (G1/W3/R volgens de regel, ook als er niet gehandeld werd)
en — bij de beheerder — de bottrades van alle deelnemers uit de hoofd-engine.
Eerlijk: < 30 trades zegt vrijwel niets; dat staat er altijd bij. Alleen lezen.
"""
from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

TARGET_R, DEFAULT_SD = 0.10, 1.2


def stats(rs: list[float]) -> dict:
    n = len(rs)
    if not n:
        return {"n": 0}
    m = sum(rs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in rs) / (n - 1)) if n > 1 else 0.0
    t = m / sd * math.sqrt(n) if sd else 0.0
    need = math.ceil((2 * (sd or DEFAULT_SD) / TARGET_R) ** 2)
    return {"n": n, "gem": m, "t": t, "totaal": sum(rs), "winst_pct": 100 * sum(1 for x in rs if x > 0) / n, "nodig": need}


def bot_trades(conn) -> dict:
    legs: dict[str, list[float]] = {}
    rows = conn.execute("SELECT t.side, t.price_open, t.price_close, o.client_id, o.sl FROM trades t "
                        "JOIN orders o ON o.ticket = t.ticket").fetchall()
    for side, po, pc, cid, sl in rows:
        parts = (cid or "").split("-")
        if len(parts) >= 2 and parts[1].startswith("T"):
            continue                                    # handmatige testtrade (fase 5), geen strategie
        leg = parts[1] if len(parts) >= 3 and parts[1] in ("G1", "W3", "R", "AI") else ("G1" if side == "BUY" else "W3")
        if not sl or sl == po:
            continue
        sign = 1 if side == "BUY" else -1
        legs.setdefault(leg, []).append(sign * (pc - po) / abs(po - sl))
    return legs


def manual_trades(conn) -> list[float]:
    try:
        rows = conn.execute("SELECT side, entry, sl, exit FROM manual_trades WHERE close_utc IS NOT NULL").fetchall()
    except sqlite3.Error:
        return []
    out = []
    for side, e, sl, x in rows:
        if sl and sl != e and x is not None:
            out.append((1 if side == "BUY" else -1) * (x - e) / abs(e - sl))
    return out


def shadow(conn) -> dict:
    out = {}
    for tbl, variants in (("g1w3_shadow", ("G1_basis", "W3_basis")), ("r_shadow", ("R_basis",))):
        for v in variants:
            try:
                out[v] = [r[0] for r in conn.execute(f"SELECT result_r FROM {tbl} WHERE variant=? AND result_r IS NOT NULL",
                                                     (v,))]
            except sqlite3.Error:
                out[v] = []
    return out


def hub_trades(hub_path: Path) -> dict:
    if not hub_path.exists():
        return {}
    c = sqlite3.connect(f"file:{hub_path}?mode=ro", uri=True, timeout=5)
    try:
        legs: dict[str, list[float]] = {}
        codes = set()
        for code, d in c.execute("SELECT code, data FROM records WHERE soort='bottrade'"):
            x = json.loads(d)
            if x.get("resultaat_R") is not None:
                legs.setdefault(x.get("poot") or "?", []).append(x["resultaat_R"])
                codes.add(code)
        return {"poten": legs, "deelnemers": len(codes)}
    except sqlite3.Error:
        return {}
    finally:
        c.close()


def line(name: str, s: dict) -> str:
    if not s.get("n"):
        return f"{name}: nog geen trades"
    return (f"{name}: n {s['n']} · gem {s['gem']:+.2f}R · totaal {s['totaal']:+.1f}R · winst {s['winst_pct']:.0f}% · "
            f"t {s['t']:.1f} · nodig ±{s['nodig']}")


def report(conn, hub_path: Path | None = None) -> str:
    L = ["🔬 BEWIJS TOT NU TOE (echte demotrades)",
         f"'nodig' = aantal trades om een voordeel van {TARGET_R}R per trade aan te tonen (t ≥ 2).", ""]
    bt = bot_trades(conn)
    for leg in ("G1", "W3", "R", "AI"):
        L.append(line(f"Bot {leg}", stats(bt.get(leg, []))))
    L.append(line("Handmatig (jij)", stats(manual_trades(conn))))
    sh = shadow(conn)
    L += ["", "Leerlus (regel gevolgd, ook zonder order):"]
    L += [line(f"  {k}", stats(v)) for k, v in sh.items()]
    if hub_path is not None:
        h = hub_trades(hub_path)
        if h.get("deelnemers"):
            L += ["", f"Hoofd-engine ({h['deelnemers']} deelnemer(s), bottrades):"]
            L += [line(f"  {k}", stats(v)) for k, v in sorted(h["poten"].items())]
    total = sum(len(v) for v in bt.values())
    L += ["", "Oordeel: " + ("te weinig trades voor een oordeel — dit is pas het begin." if total < 30 else
                            "zie t-waarden: pas bij t ≥ 2 over voldoende trades is er een aanwijzing, geen bewijs.")]
    return "\n".join(L)


def summary_line(conn) -> str:
    bt = bot_trades(conn)
    parts = [f"{k} {len(v)}× {sum(v):+.1f}R" for k, v in sorted(bt.items())]
    man = manual_trades(conn)
    if man:
        parts.append(f"handmatig {len(man)}× {sum(man):+.1f}R")
    return "Bewijs live: " + (", ".join(parts) if parts else "nog geen gesloten trades") + " (/bewijs)"
