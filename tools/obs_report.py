"""Overzicht van alle observaties uit de bot-database (alleen lezen): S1 (+ AI-advies meedoen/overslaan), G1-weekend,
tradedagboek. Vooraf vastgelegde AI-evaluatie (fase 6): gem S1-R op 'meedoen'- vs 'overslaan'-dagen (Welch-t).
Gebruik: python tools/obs_report.py [pad naar bot.sqlite]"""
from __future__ import annotations

import math
import sqlite3
import sys
from pathlib import Path


def stats(xs):
    n = len(xs)
    if n == 0:
        return "0 metingen"
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    t = m / (sd / math.sqrt(n)) if sd else 0.0
    return f"{n} metingen | gem {m:+.3f} | t {t:.2f} | winst {100 * sum(x > 0 for x in xs) / n:.0f}%"


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return "te weinig metingen"
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    va = sum((x - ma) ** 2 for x in a) / (len(a) - 1)
    vb = sum((x - mb) ** 2 for x in b) / (len(b) - 1)
    se = math.sqrt(va / len(a) + vb / len(b))
    return f"verschil {ma - mb:+.3f} R, t {(ma - mb) / se:.2f}" if se else "geen spreiding"


def has(c, table):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def cols(c, table):
    return {r[1] for r in c.execute(f"PRAGMA table_info({table})")}


def report(path) -> str:
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = ["OBSERVATIE-OVERZICHT (alleen lezen)"]
    if has(c, "s1_obs"):
        r = [x[0] for x in c.execute("SELECT result_r FROM s1_obs WHERE result_r IS NOT NULL ORDER BY day")]
        out.append(f"S1 (R): {stats(r)}")
        if "ai_meedoen" in cols(c, "s1_obs"):
            rows = c.execute("SELECT ai_meedoen, result_r FROM s1_obs WHERE result_r IS NOT NULL AND ai_meedoen IS NOT NULL").fetchall()
            a = [x for f, x in rows if f == 1]
            b = [x for f, x in rows if f == 0]
            out.append(f"  AI meedoen: {stats(a)}")
            out.append(f"  AI overslaan: {stats(b)}")
            out.append(f"  AI-evaluatie: {welch(a, b)}")
        else:
            out.append("  AI-observatie nog niet actief in deze database")
    if has(c, "g1_obs"):
        g = [x[0] for x in c.execute("SELECT result_pct FROM g1_obs WHERE result_pct IS NOT NULL ORDER BY week")]
        out.append(f"G1 weekend (%): {stats(g)}")
    else:
        out.append("G1 weekend: nog niet actief")
    if has(c, "journal"):
        n = c.execute("SELECT COUNT(*) FROM journal").fetchone()[0]
        out.append(f"Tradedagboek: {n} notities")
    c.close()
    return "\n".join(out)


if __name__ == "__main__":
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data" / "bot.sqlite"
    print(report(p))
