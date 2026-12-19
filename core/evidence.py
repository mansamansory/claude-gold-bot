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
LEGS = ("G1", "W3", "R", "AI", "AIB", "DAG", "AIDAG", "TL")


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
        leg = parts[1] if len(parts) >= 3 and parts[1] in LEGS else ("G1" if side == "BUY" else "W3")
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
    for leg in LEGS:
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
    L += ai_shadow_lines(conn)
    try:
        L += ["", order_kpi_line(conn)]
    except sqlite3.Error:
        pass
    try:
        from news.macro_surprise import macro_lines
        L += macro_lines(conn)
        from news.kanaal_signalen import kanaal_lines
        L += kanaal_lines(conn)
        L.append(ai_vooruit_line(conn))
    except Exception:
        pass
    L.append(aidag_line(conn, bt.get("AIDAG", [])))
    total = sum(len(v) for v in bt.values())
    req = required_t()
    L += ["", "Oordeel: " + ("te weinig trades voor een oordeel — dit is pas het begin." if total < 30 else
                            f"t ≥ 2 = hooguit een aanwijzing; BEWIJS pas bij t ≥ {req:.2f} (correctie voor alle "
                            "geteste hypotheses, research/teller.py) én een vooraf vastgelegde test.")]
    return "\n".join(L)


def required_t() -> float:
    try:
        from research.teller import load, required_t as rt
        return rt(load()["totaal"])
    except Exception:
        return 3.57


def ai_shadow_lines(conn) -> list[str]:
    """AI-poot: schaduwmetingen van elk uurvoorstel + kalibratie (geeft hoger vertrouwen ook beter resultaat?)."""
    try:
        from strategy.ai_learning import stats as ai_stats
        s = ai_stats(conn)
    except Exception:
        return []
    if not s.get("n"):
        return ["", "AI-schaduwmetingen: nog geen (elk uurvoorstel wordt achteraf nagerekend)."]
    L = ["", f"AI-schaduwmetingen (elk uurvoorstel, na kosten): n {s['n']} · gem {s['gem_r']:+.2f}R · "
             f"winst {s['winst_pct']}% · t {s['t']:.1f}"]
    pv = s.get("per_vertrouwen", {})
    if pv:
        L.append("  Kalibratie vertrouwen → resultaat: " + " · ".join(f"{k}: {v['gem_r']:+.2f}R (n {v['n']})"
                                                                   for k, v in pv.items()))
        ks = [k for k in ("<0.4", "0.4-0.6", "0.6-0.8", ">=0.8") if k in pv and pv[k]["n"] >= 10]
        if len(ks) >= 2:
            ok = pv[ks[-1]]["gem_r"] > pv[ks[0]]["gem_r"]
            L.append("  → " + ("hoger vertrouwen geeft (nog) beter resultaat" if ok else
                               "hoger vertrouwen geeft GEEN beter resultaat: het vertrouwen van het model is (nog) niet bruikbaar"))
        else:
            L.append("  → te weinig metingen per vertrouwensniveau (min. 10) voor een kalibratie-oordeel")
    rt = s.get("richtingstoets")
    if rt and rt.get("metingen"):
        L.append(f"  Richtingstoets (AI vs omgekeerde richting, {rt['clusters']} onafhankelijke clusters uit "
                 f"{rt['metingen']} metingen): AI {rt['ai_r']:+.2f}R · omgekeerd {rt['spiegel_r']:+.2f}R · t {rt['t']:.1f}")
        L.append(f"  → {rt['oordeel']}")
    return L


def order_kpis(conn, since_iso: str | None = None, until_iso: str | None = None) -> dict:
    """Orderafhandeling per periode (UTC-ISO-grenzen, None = open): aantal orders, vulgraad, afwijzingen per
    categorie, gemiddelde/maximale slippage (USD per eenheid, positief = slechter voor ons) en deelvullingen.
    Orders die nog PENDING/UNKNOWN zijn tellen mee als 'open' maar niet in de vulgraad. Alleen lezen."""
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(orders)")}
    except sqlite3.Error:
        return {"orders": 0}
    if "category" not in cols:
        return {"orders": 0}
    q, args = "SELECT status, category, slippage_usd FROM orders WHERE 1=1", []
    if since_iso:
        q += " AND ts_utc >= ?"
        args.append(since_iso)
    if until_iso:
        q += " AND ts_utc < ?"
        args.append(until_iso)
    rows = conn.execute(q, tuple(args)).fetchall()
    filled = [r for r in rows if r[0] == "FILLED"]
    open_ = [r for r in rows if r[0] in ("PENDING", "UNKNOWN")]
    decided = len(rows) - len(open_)
    rejects: dict[str, int] = {}
    for st, cat, _ in rows:
        if st not in ("FILLED", "PENDING", "UNKNOWN"):
            k = cat or st
            rejects[k] = rejects.get(k, 0) + 1
    slips = [r[2] for r in filled if r[2] is not None]
    return {"orders": len(rows), "gevuld": len(filled), "open": len(open_),
            "vulgraad": (100 * len(filled) / decided) if decided else None, "afwijzingen": rejects,
            "slip_n": len(slips), "slip_gem": (sum(slips) / len(slips)) if slips else None,
            "slip_max": max(slips) if slips else None,
            "deelvullingen": sum(1 for r in filled if r[1] == "PARTIAL")}


def order_kpi_line(conn, days: int = 30) -> str:
    """Eén regel voor /bewijs: orderafhandeling van de laatste `days` dagen (UTC)."""
    from datetime import timedelta
    from core.timeutil import iso, utc_now
    k = order_kpis(conn, iso(utc_now() - timedelta(days=days)))
    if not k.get("orders"):
        return f"Orderafhandeling ({days} d): nog geen orders"
    parts = [f"{k['orders']} orders", f"gevuld {k['gevuld']}"
             + (f" ({k['vulgraad']:.0f}%)" if k["vulgraad"] is not None else "")]
    if k["afwijzingen"]:
        parts.append("niet gevuld " + ", ".join(f"{c} {n}" for c, n in sorted(k["afwijzingen"].items())))
    if k["open"]:
        parts.append(f"open/onbekend {k['open']}")
    if k["slip_n"]:
        parts.append(f"slippage gem {k['slip_gem']:+.2f} / max {k['slip_max']:+.2f} USD (n {k['slip_n']})")
    parts.append(f"deelvullingen {k['deelvullingen']}")
    return f"Orderafhandeling ({days} d): " + " · ".join(parts)


def summary_line(conn) -> str:
    bt = bot_trades(conn)
    parts = [f"{k} {len(v)}× {sum(v):+.1f}R" for k, v in sorted(bt.items())]
    man = manual_trades(conn)
    if man:
        parts.append(f"handmatig {len(man)}× {sum(man):+.1f}R")
    return "Bewijs live: " + (", ".join(parts) if parts else "nog geen gesloten trades") + " (/bewijs)"


def aidag_line(conn, rs: list[float]) -> str:
    """Eigen AI-daghandelpositie (AIDAG, eigenaar 16-12-2026 16:22): apart gemeten — trades + keuzes van de AI."""
    s = stats(rs)
    head = (f"AI-daghandel (AIDAG, ONBEWEZEN): n {s['n']} · gem {s['gem']:+.2f} R · totaal {s['totaal']:+.1f} R"
            if s.get("n") else "AI-daghandel (AIDAG, ONBEWEZEN): n 0 · nog geen gesloten trades")
    try:
        rows = conn.execute("SELECT daghandel, COUNT(*), SUM(CASE WHEN daghandel_status='instap' THEN 1 ELSE 0 END) "
                            "FROM ai_decisions WHERE daghandel IN ('BUY','SELL') GROUP BY daghandel").fetchall()
    except sqlite3.Error:
        rows = []
    if rows:
        head += " · keuzes AI: " + ", ".join(f"{d} {n}× (instap {i or 0})" for d, n, i in rows)
    return head


# ------------------------------------------------------------------ sequentiële toets AI (research/prereg_ai_vooruit.md)
AI_VOORUIT_START = "2026-12-16T13:29"


def sequential(rs: list[float], tau: float = 0.2, alpha: float = 0.05, min_sigma: float = 1.0) -> dict:
    """Mixture-SPRT op het gemiddelde (H0 = 0), altijd geldig: mag na elke trade worden afgelezen."""
    import math
    n = len(rs)
    if n < 2:
        return {"n": n, "status": "LOOPT", "gem_r": round(rs[0], 3) if rs else None}
    m = sum(rs) / n
    sd = max(min_sigma, math.sqrt(sum((x - m) ** 2 for x in rs) / (n - 1)))
    v, t2 = sd * sd, tau * tau
    lam = math.sqrt(v / (v + n * t2)) * math.exp(n * n * t2 * m * m / (2 * v * (v + n * t2)))
    half = math.sqrt((v + n * t2) / (n * n * t2) * v * (2 * math.log(1 / alpha) + math.log((v + n * t2) / v)))
    lo, hi = m - half, m + half
    if lam >= 1 / alpha and m > 0:
        status = "BEWEZEN POSITIEF"
    elif n >= 30 and hi < 0.10:
        status = "GEEN BRUIKBARE VOORSPRONG"
    else:
        status = "LOOPT"
    return {"n": n, "gem_r": round(m, 3), "sd": round(sd, 2), "lambda": round(lam, 2), "interval": [round(lo, 3), round(hi, 3)],
            "status": status}


def ai_vooruit(conn) -> dict:
    rows = conn.execute("SELECT t.side, t.price_open, t.price_close, o.sl FROM trades t JOIN orders o ON o.ticket = t.ticket "
                        "WHERE o.client_id LIKE '%-AI-%' AND o.ts_utc >= ? ORDER BY t.close_utc", (AI_VOORUIT_START,)).fetchall()
    rs = [(1 if s == "BUY" else -1) * (pc - po) / abs(po - sl) for s, po, pc, sl in rows if sl and po and pc is not None and sl != po]
    return sequential(rs)


def ai_vooruit_line(conn) -> str:
    try:
        d = ai_vooruit(conn)
    except Exception:
        return "AI vooruit-meting: niet beschikbaar"
    if d["n"] < 2:
        return f"AI vooruit-meting (regelboek sinds 16-12): {d['n']} trade(s), status LOOPT"
    lo, hi = d["interval"]
    return (f"AI vooruit-meting (regelboek sinds 16-12): {d['n']} trades, gem {d['gem_r']:+.2f} R, "
            f"altijd-geldig 95%-interval [{lo:+.2f}; {hi:+.2f}] R → {d['status']}")
