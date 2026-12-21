"""KANTOOR 2 — eigen tak van de engine (eigenaar 21-12-2026 11:41, keuze "EA blijft, engine bewaakt").

Kantoor 2 = FTMO-demo met de externe robot K2_GroteBar (EA in de FTMO-MetaTrader). Deze tak OPENT NOOIT TRADES.
Hij bewaakt:
  1. meldingen   — Telegram bij elke nieuwe K2-positie (robot of handmatig) en bij elke sluiting (resultaat in $ en R);
  2. bewijs      — elke gesloten K2-trade in data/k2/k2.sqlite met R (= resultaat / beginrisico tot de stop);
  3. veiligheid  — dagverlies en totaalverlies t.o.v. de FTMO-grenzen: waarschuwen en een K2-veiligheidsstop
                   (melding; posities sluiten alleen als 'sluit_posities_bij_stop' aan staat — standaard UIT, de EA
                   blijft dan onaangeroerd);
  4. schaduw     — de engine rekent de GroteBar-regels zelf mee op de FTMO-H4-candles en telt of de EA precies
                   dezelfde instappen doet. Dat is de voorbereiding op 'engine neemt de EA over' (eigenaar 21-12 11:45:
                   pas als het ingeleerd én bewezen winstgevend is; poort: PF na kosten ≥ 1,30 t/m 2020 én vanaf 2021
                   plus een bewezen gelijkloop schaduw = EA).
Pure logica (geen MT5) — tools/kantoor2_bewaker.py levert de gegevens en verstuurt de berichten.
Tijd: alle vergelijkingen in UTC; servertijd FTMO = New York + 7 uur (core.timeutil)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from core.timeutil import ensure_utc, fmt_nl, iso, ny_close_offset, parse_iso

HDR = "CLAUDE GOLD BOT · 🏢 KANTOOR 2 (FTMO-demo)"
ROBOT = "K2_GroteBar"
CONTRACT = 100.0                                    # XAUUSD: 1 lot = 100 ounce

DEFAULT = {"enabled": True, "startsaldo": 10000.0, "dag_waarschuw_pct": 3.0, "dag_stop_pct": 4.0,
           "max_verlies_pct": 8.0, "sluit_posities_bij_stop": False, "interval_s": 10,
           "body_atr": 1.75, "sl_atr": 2.3, "tp_atr": 1.6}


def server_dag(utc_dt: datetime) -> str:
    """Handelsdag zoals de FTMO-server hem telt (servertijd = NY + 7 u, dag wisselt om 00:00 servertijd)."""
    u = ensure_utc(utc_dt)
    return (u + timedelta(seconds=ny_close_offset(u))).date().isoformat()


def atr(bars: list[dict], period: int, shift: int) -> float:
    """SMA van de true range, candle 'shift' (vanaf de nieuwste, 0 = lopende) meegeteld — zoals de EA."""
    n = len(bars)
    s = 0.0
    for i in range(shift, shift + period):
        b, pc = bars[n - 1 - i], bars[n - 2 - i]["close"]
        s += max(b["high"] - b["low"], abs(b["high"] - pc), abs(b["low"] - pc))
    return s / period


def grotebar_signaal(bars: list[dict], cfg: dict) -> dict | None:
    """Regel van de EA op de laatst GESLOTEN H4-candle (bars oud→nieuw, laatste = lopende candle)."""
    if len(bars) < 45:
        return None
    b1 = bars[-2]
    a20, a14 = atr(bars, 20, 1), atr(bars, 14, 1)
    if a20 <= 0 or a14 <= 0 or b1["close"] - b1["open"] <= cfg["body_atr"] * a20:
        return None
    return {"bar": bars[-1]["time"], "atr14": round(a14, 2), "sl_afstand": round(cfg["sl_atr"] * a14, 2),
            "tp_afstand": round(cfg["tp_atr"] * a14, 2)}


def risico_usd(open_px: float, sl: float | None, volume: float) -> float | None:
    if not sl:
        return None
    return round(abs(open_px - sl) * volume * CONTRACT, 2)


class K2Tak:
    def __init__(self, data_dir: Path, cfg: dict | None = None):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.cfg = {**DEFAULT, **(cfg or {})}
        self.sp = self.dir / "tak_state.json"
        try:
            self.st = json.loads(self.sp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.st = {}
        self.db = sqlite3.connect(str(self.dir / "k2.sqlite"))
        self.db.execute("CREATE TABLE IF NOT EXISTS trades (deal INTEGER PRIMARY KEY, ticket INTEGER, robot TEXT, side TEXT, "
                        "volume REAL, open_px REAL, sl0 REAL, sluit_px REAL, winst REAL, risico REAL, r REAL, reden TEXT, "
                        "open_utc TEXT, sluit_utc TEXT)")
        self.db.commit()

    # ---------------------------------------------------------------- opslag
    def bewaar(self) -> None:
        tmp = self.sp.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.st, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.sp)

    def reset_stop(self, wie: str) -> str:
        if not self.st.get("stop"):
            return "K2: er is geen veiligheidsstop actief."
        self.st["stop"] = None
        self.bewaar()
        return f"K2-veiligheidsstop opgeheven ({wie})."

    # ---------------------------------------------------------------- hoofdstap
    def stap(self, snap: dict, bars: list[dict] | None, now: datetime) -> dict:
        """Eén bewakingsronde. Geeft {'berichten': [...], 'sluit_alles': bool, 'status': {...}}."""
        uit = {"berichten": [], "sluit_alles": False}
        if not snap.get("verbonden"):
            uit["status"] = self.status(snap, now)
            return uit
        eerste = "bekend" not in self.st
        bekend = self.st.setdefault("bekend", {})
        gezien = set(self.st.setdefault("deals", []))
        pos = {str(p["ticket"]): p for p in snap.get("posities", [])}

        # 1. nieuwe posities
        for t, p in pos.items():
            if t in bekend:
                continue
            bekend[t] = {"side": p["side"], "volume": p["volume"], "open": p["open"], "sl0": p.get("sl"),
                         "tp0": p.get("tp"), "robot": p.get("robot", "handmatig"), "tijd_utc": p.get("tijd_utc"),
                         "risico": risico_usd(p["open"], p.get("sl"), p["volume"])}
            if not eerste:
                wie = p.get("robot", "handmatig")
                if p.get("sl"):
                    uit["berichten"].append(f"{HDR}\n\n🟢 Nieuwe positie · {wie}\n{p['side']} {p['volume']} @ {p['open']:.2f}"
                                            f"\nSL {p['sl']:.2f} · " + (f"TP {p['tp']:.2f}" if p.get("tp") else "geen TP"))
                else:
                    uit["berichten"].append(f"{HDR}\n\n⚠️ Nieuwe positie ZONDER stop-loss · {wie}\n"
                                            f"{p['side']} {p['volume']} @ {p['open']:.2f}")
                self._schaduw_ea_instap(p, now)

        # 2. gesloten trades → bewijs + melding
        for d in snap.get("gesloten", []):
            did = int(d.get("deal", d["ticket"]))
            if did in gezien:
                continue
            gezien.add(did)
            if eerste:
                continue
            b = bekend.pop(str(d["ticket"]), None) or {}
            risico = b.get("risico")
            r = round(d["winst"] / risico, 2) if risico else None
            self.db.execute("INSERT OR IGNORE INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (did, d["ticket"], b.get("robot", d.get("robot")), b.get("side"), d["volume"], b.get("open"),
                             b.get("sl0"), d["prijs"], d["winst"], risico, r, d.get("reden", ""), b.get("tijd_utc"),
                             d.get("tijd_utc")))
            self.db.commit()
            ik = "✅" if d["winst"] > 0 else "🔻"
            uit["berichten"].append(
                f"{HDR}\n\n{ik} Gesloten · {b.get('robot', d.get('robot', '?'))}\n{b.get('side', '')} {d['volume']}"
                + (f" @ {b['open']:.2f}" if b.get("open") else "") + f" → {d['prijs']:.2f}"
                + (f" ({d['reden']})" if d.get("reden") else "")
                + f"\nResultaat {d['winst']:+.2f} USD" + (f" · {r:+.2f} R" if r is not None else "")
                + f"\n{self.bewijs_regel()}")
        for t in [t for t in bekend if t not in pos]:          # verdwenen zonder (nog) gezien deal: na 1 u opruimen
            bekend[t].setdefault("weg_sinds", iso(now))
            if (now - parse_iso(bekend[t]["weg_sinds"])).total_seconds() > 3600:
                bekend.pop(t)
        self.st["deals"] = sorted(gezien)[-2000:]

        # 3. veiligheid (dag- en totaalverlies, FTMO-stijl)
        uit["sluit_alles"] = self._veiligheid(snap, now, uit["berichten"])

        # 4. schaduw: rekent de EA-regel mee
        if bars:
            self._schaduw(bars, pos, now)
        if eerste:
            uit["berichten"].append(f"{HDR}\n\n🔌 K2-tak van de engine gestart (bewaken, geen eigen trades).\n"
                                    f"{len(pos)} open positie(s) · saldo {snap['account']['saldo']:.2f}")
        uit["status"] = self.status(snap, now)
        self.bewaar()
        return uit

    # ---------------------------------------------------------------- veiligheid
    def _veiligheid(self, snap: dict, now: datetime, msgs: list) -> bool:
        a = snap["account"]
        dag = server_dag(now)
        d = self.st.get("dag") or {}
        if d.get("key") != dag:
            d = {"key": dag, "saldo_start": a["saldo"], "gewaarschuwd": False}
            st = self.st.get("stop")
            if st and st.get("soort") == "dag":                 # dagstop vervalt bij een nieuwe handelsdag
                self.st["stop"] = None
                msgs.append(f"{HDR}\n\n🔓 Nieuwe handelsdag: K2-dagstop vervallen.")
        self.st["dag"] = d
        dag_pct = max(0.0, (d["saldo_start"] - a["equity"]) / d["saldo_start"] * 100) if d["saldo_start"] else 0.0
        tot_pct = max(0.0, (self.cfg["startsaldo"] - a["equity"]) / self.cfg["startsaldo"] * 100)
        self.st["dag_pct"], self.st["tot_pct"] = round(dag_pct, 2), round(tot_pct, 2)
        stop = self.st.get("stop")
        if not stop:
            soort = ("totaal" if tot_pct >= self.cfg["max_verlies_pct"] else
                     "dag" if dag_pct >= self.cfg["dag_stop_pct"] else None)
            if soort:
                stop = {"soort": soort, "sinds": iso(now), "laatste_melding": iso(now),
                        "reden": (f"totaalverlies {tot_pct:.1f}% ≥ {self.cfg['max_verlies_pct']}%" if soort == "totaal"
                                  else f"dagverlies {dag_pct:.1f}% ≥ {self.cfg['dag_stop_pct']}%")}
                self.st["stop"] = stop
                msgs.append(f"{HDR}\n\n🛑 K2-VEILIGHEIDSSTOP: {stop['reden']}.\n"
                            + ("Alle K2-posities worden gesloten (sluit_posities_bij_stop staat aan)."
                               if self.cfg["sluit_posities_bij_stop"] else
                               "De EA handelt zelf en wordt niet aangeraakt — kijk in de FTMO-MetaTrader of je hem "
                               "wilt stoppen (Algo Trading uit).")
                            + ("\nOpheffen: /k2_reset." if soort == "totaal" else "\nVervalt bij de nieuwe handelsdag."))
                return bool(self.cfg["sluit_posities_bij_stop"])
            if dag_pct >= self.cfg["dag_waarschuw_pct"] and not d.get("gewaarschuwd"):
                d["gewaarschuwd"] = True
                msgs.append(f"{HDR}\n\n⚠️ K2 dagverlies {dag_pct:.1f}% (waarschuwing bij {self.cfg['dag_waarschuw_pct']}%, "
                            f"stop bij {self.cfg['dag_stop_pct']}%; FTMO-grens 5%).")
            return False
        if (now - parse_iso(stop["laatste_melding"])).total_seconds() >= 3600:
            stop["laatste_melding"] = iso(now)
            msgs.append(f"{HDR}\n\n🛑 K2-veiligheidsstop nog actief: {stop['reden']} "
                        f"(dag {dag_pct:.1f}% · totaal {tot_pct:.1f}%).")
        return bool(self.cfg["sluit_posities_bij_stop"]) and bool(snap.get("posities"))

    # ---------------------------------------------------------------- schaduw (voorbereiding overname)
    def _schaduw(self, bars: list[dict], pos: dict, now: datetime) -> None:
        sh = self.st.setdefault("schaduw", {"laatste_bar": None, "open": None, "dag": None,
                                            "beide": 0, "alleen_engine": 0, "alleen_ea": 0, "log": []})
        bar = bars[-1]["time"]
        if sh["laatste_bar"] == bar:
            return
        # vorige schaduwinstap afronden: deed de EA hem ook?
        if sh.get("open"):
            o = sh["open"]
            if o.get("ea"):
                sh["beide"] += 1
            else:
                sh["alleen_engine"] += 1
            sh["log"] = (sh["log"] + [{"bar_utc": o["bar_utc"], "engine": True, "ea": bool(o.get("ea"))}])[-50:]
            sh["open"] = None
        sh["laatste_bar"] = bar
        if any(p.get("robot") == ROBOT for p in pos.values()):    # EA beheert een positie → geen nieuwe instap
            return
        sig = grotebar_signaal(bars, self.cfg)
        bar_utc = bars[-1].get("utc")
        dag = server_dag(parse_iso(bar_utc)) if bar_utc else None
        if sig and dag != sh.get("dag"):
            sh["dag"] = dag
            sh["open"] = {"bar_utc": bar_utc, "ea": False, **sig}

    def _schaduw_ea_instap(self, p: dict, now: datetime) -> None:
        if p.get("robot") != ROBOT:
            return
        sh = self.st.setdefault("schaduw", {"laatste_bar": None, "open": None, "dag": None,
                                            "beide": 0, "alleen_engine": 0, "alleen_ea": 0, "log": []})
        if sh.get("open"):
            sh["open"]["ea"] = True
        else:
            sh["alleen_ea"] += 1
            sh["log"] = (sh["log"] + [{"bar_utc": p.get("tijd_utc"), "engine": False, "ea": True}])[-50:]

    # ---------------------------------------------------------------- rapportage
    def bewijs(self, robot: str | None = ROBOT) -> dict:
        q = "SELECT winst, r FROM trades" + (" WHERE robot = ?" if robot else "")
        rows = self.db.execute(q, (robot,) if robot else ()).fetchall()
        w = [x[0] for x in rows]
        rs = [x[1] for x in rows if x[1] is not None]
        g, v = sum(x for x in w if x > 0), -sum(x for x in w if x < 0)
        return {"n": len(w), "winst": round(sum(w), 2), "winrate": round(100 * sum(x > 0 for x in w) / len(w), 1) if w else None,
                "gem_r": round(sum(rs) / len(rs), 2) if rs else None, "pf": round(g / v, 2) if v else None}

    def bewijs_regel(self) -> str:
        b = self.bewijs()
        if not b["n"]:
            return "Bewijs GroteBar (demo): nog geen gesloten robot-trades."
        return (f"Bewijs GroteBar (demo, ONBEWEZEN): {b['n']} trades · {b['winst']:+.2f} USD · winst {b['winrate']}%"
                + (f" · gem {b['gem_r']:+.2f} R" if b["gem_r"] is not None else "")
                + (f" · PF {b['pf']}" if b["pf"] is not None else ""))

    def status(self, snap: dict, now: datetime) -> dict:
        sh = self.st.get("schaduw") or {}
        return {"tijd_utc": iso(now), "verbonden": bool(snap.get("verbonden")), "fout": snap.get("fout"),
                "account": snap.get("account"), "open": len(snap.get("posities", [])),
                "dag_pct": self.st.get("dag_pct"), "tot_pct": self.st.get("tot_pct"), "stop": self.st.get("stop"),
                "bewijs": self.bewijs(), "bewijs_alles": self.bewijs(None),
                "schaduw": {k: sh.get(k, 0) for k in ("beide", "alleen_engine", "alleen_ea")},
                "grenzen": {k: self.cfg[k] for k in ("dag_waarschuw_pct", "dag_stop_pct", "max_verlies_pct",
                                                     "sluit_posities_bij_stop")}}


def status_tekst(st: dict | None, nu: datetime) -> str:
    """Tekst voor /k2 in de engine (leest data/k2/status.json; de engine zelf koppelt nooit aan FTMO)."""
    if not st:
        return f"{HDR}\nDe K2-tak draait nog niet (geen status). De waakhond start hem binnen een minuut."
    leeftijd = (nu - parse_iso(st["tijd_utc"])).total_seconds()
    a = st.get("account") or {}
    b, s, g = st.get("bewijs") or {}, st.get("schaduw") or {}, st.get("grenzen") or {}
    stop = st.get("stop")
    regels = [HDR, f"Tak: {'actief' if leeftijd < 90 else f'GEEN contact sinds {int(leeftijd // 60)} min'} · "
                   f"bijgewerkt {fmt_nl(parse_iso(st['tijd_utc']))[11:19]}",
              f"FTMO: {'verbonden' if st.get('verbonden') else 'NIET verbonden'}"
              + (f" · saldo {a.get('saldo', 0):.2f} · equity {a.get('equity', 0):.2f}" if a else "")
              + (f" · ⚠️ {st['fout']}" if st.get("fout") else ""),
              f"Open: {st.get('open', 0)} · dagverlies {st.get('dag_pct') or 0:.1f}% (stop {g.get('dag_stop_pct')}%) · "
              f"totaal {st.get('tot_pct') or 0:.1f}% (stop {g.get('max_verlies_pct')}%)",
              f"Veiligheidsstop: {'🛑 ' + stop['reden'] if stop else 'nee'}",
              "Bewijs GroteBar (demo, ONBEWEZEN): " + (f"{b['n']} trades · {b['winst']:+.2f} USD · winst {b['winrate']}%"
                                                        + (f" · gem {b['gem_r']:+.2f} R" if b.get('gem_r') is not None else "")
                                                        + (f" · PF {b['pf']}" if b.get('pf') is not None else "")
                                                        if b.get("n") else "nog geen gesloten trades"),
              f"Schaduw (engine rekent de EA-regel mee): samen {s.get('beide', 0)} · alleen engine {s.get('alleen_engine', 0)} "
              f"· alleen EA {s.get('alleen_ea', 0)}",
              "Overname door de engine pas na: PF ≥ 1,30 na kosten t/m 2020 én vanaf 2021, genoeg demo-trades en "
              "schaduw = EA. Eigen trades: geen (alleen bewaken)."]
    return "\n".join(regels)
