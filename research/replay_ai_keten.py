"""Naspeeltest van de VOLLEDIGE AI-keten op historische koersen (verzoek eigenaar 15-12-2026: "backtest alle nieuwe
onderdelen tot ze daadwerkelijk werken, ik wil geen foutje terugvinden").

Doel: FOUTEN vinden, niet winst meten. Het taalmodel wordt vervangen door een nep-model dat bewust ook onzin,
ongeldige getallen en kapotte JSON terugstuurt. Alles daarna is de echte botcode:
marktbeeld (incl. marktstructuur, tijdsprofiel, signalen andere poten) → besluit → codecontrole → instap-signaal →
positie → winstbescherming → sluiten → direct opnieuw kijken → schaduwscore → leerlus (lessen, werkboek, terugdraaien).

Gecontroleerde regels (invarianten); elke overtreding wordt geteld en getoond:
 I1 geen enkele fout/uitzondering in de keten;
 I2 elk uitgevoerd AI-besluit ('instap') heeft BUY/SELL, vertrouwen ≥ minimum, stop 0,25–0,8% en doel 1,5–5× de stop;
 I3 nooit meer AI-posities dan ai_trader.max_posities (10) tegelijk; elke AI-positie ≤ 0,6% risico;
 I9 geen AI-stop kleiner dan 0,5% (min_stop middel) en geen AI-instap binnen 60 min na een AI-verlies;
 I8 alle open AI-posities samen nooit meer dan 6% risico; geen enkele positie groter dan een normale 2%-positie;
 I4 vaste kijkmomenten max 4 per uur; extra 'na_sluiting'-vragen minstens 10 minuten uit elkaar;
 I5 schaduwscores = onafhankelijke herberekening (steekproef);
 I6 winstbescherming sluit alleen AI-posities met ≥ €50 netto en een M1-bevestiging;
 I7 elk marktbeeld is geldige JSON met de verplichte blokken.
Gebruik: python research/replay_ai_keten.py [van] [tot]   (standaard 2025-01-06 .. 2025-02-28)
"""
from __future__ import annotations

import bisect
import json
import random
import sys
import tempfile
import threading
import traceback
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.models import Candle, Position  # noqa: E402
from data.db import Database  # noqa: E402
from strategy import ai_learning  # noqa: E402
from strategy.ai_learning import score  # noqa: E402
from strategy.ai_trader import AITrader, build_snapshot  # noqa: E402
from strategy.winstbescherming import ProfitGuard, m1_confirms, net_eur  # noqa: E402
from core.models import SymbolSpec  # noqa: E402
from risk.risk_manager import RiskManager  # noqa: E402

SPEC = SymbolSpec("XAUUSD", 2, 0.01, 0.01, 1.0, 100.0, 0.01, 100, 0.01, 0, 0)
EQUITY = 10000.0
RM = RiskManager({"risk_per_trade_pct": 2.0, "max_volume_lots": 0.12, "min_volume_lots": 0.01})

SRC = Path("/home/claude/data_in/ft_XAUUSD_M1.csv")
REQUIRED = {"prijs", "beweging", "kansen", "niveaus", "tijdsprofiel", "marktstructuur", "h1_laatste_48",
            "jouw_gemeten_resultaten", "lessen"}
FORBIDDEN = {"signalen_strategie", "nieuws_koppen", "open_posities"}   # eigenaar 16-12: puur marktdata + regelboek


class SyncThread:
    """Draden direct uitvoeren: naspelen moet reproduceerbaar zijn."""
    def __init__(self, target=None, args=(), kwargs=None, daemon=None, name=None):
        self.t, self.a, self.k = target, args, kwargs or {}

    def start(self):
        self.t(*self.a, **self.k)


class TG:
    def __init__(self):
        self.sent = []

    def send(self, text, *a, **k):
        self.sent.append(text)


def fake_model(rnd: random.Random):
    def post(body):
        sysmsg = body.get("system", "")
        if "ONE short, concrete" in sysmsg:
            obj = {"les": rnd.choice(["Niet kopen onder weerstand", "Verkopen na CHoCH werkte", ""]), "soort": "richting"}
        elif "workbook of trading rules" in sysmsg:
            obj = {"regels": [f"regel {rnd.randint(1, 9)}" for _ in range(rnd.randint(0, 12))], "toelichting": "nep"}
        else:
            snap = json.loads(body["messages"][0]["content"])
            assert REQUIRED <= set(snap), f"marktbeeld mist {REQUIRED - set(snap)}"
            u = rnd.random()
            if u < 0.05:
                return {"content": [{"type": "text", "text": "dit is geen json {{"}], "usage": {}}
            if u < 0.10:
                obj = {"actie": "BUY", "voorkeur": "SELL", "stop": "reusachtig", "doel_x": 99, "vertrouwen": 7}
            else:
                obj = {"actie": rnd.choice(["BUY", "SELL", "NIETS", "NIETS", "SLUIT"]), "voorkeur": rnd.choice(["BUY", "SELL"]),
                       "stop": rnd.choice(["klein", "middel", "groot"]), "doel_x": rnd.choice([1.5, 2, 3, 4]),
                       "vertrouwen": round(rnd.random(), 2), "reden": "nep"}
        return {"content": [{"type": "text", "text": json.dumps(obj)}], "usage": {"input_tokens": 1, "output_tokens": 1}}
    return post


def candles(df):
    return [Candle(t.to_pydatetime(), o, h, l, c, 0) for t, o, h, l, c in
            zip(df.index, df["open"], df["high"], df["low"], df["close"])]


def main(start="2025-01-06", end="2025-02-28", seed=15) -> int:
    rnd = random.Random(seed)
    raw = pd.read_csv(SRC, usecols=["open_utc", "open", "high", "low", "close"])
    raw["open_utc"] = pd.to_datetime(raw["open_utc"], utc=True)
    raw = raw.set_index("open_utc").sort_index()
    m1df = raw[(raw.index >= pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=60)) & (raw.index < pd.Timestamp(end, tz="UTC"))]
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    tf = {k: candles(m1df.resample(r).agg(agg).dropna()) for k, r in
          (("M5", "5min"), ("M15", "15min"), ("H1", "1h"), ("D1", "1D"))}
    m1 = candles(m1df)
    m1_t = [c.open_utc for c in m1]
    closes_at = {k: [c.open_utc + d for c in v] for (k, v), d in
                 zip(tf.items(), (timedelta(minutes=5), timedelta(minutes=15), timedelta(hours=1), timedelta(days=1)))}

    tmp = Path(tempfile.mkdtemp())
    db, tg = Database(tmp / "replay.sqlite"), TG()
    cfg = {"regels": {"aan": False}, "enabled": True, "provider": "anthropic", "interval_minuten": 15, "max_per_dag": 0, "min_vertrouwen": 0.6,
           "max_posities": 10, "max_risico_totaal_pct": 6.0, "risico_per_positie_pct": 0.6, "min_stop": "middel", "afkoelen_minuten": 60,
           "max_calls_per_dag": 110, "leren": {"max_lessen_per_dag": 8, "min_nieuwe_metingen": 15}}
    ai = AITrader(cfg, db, tg, "nep", post=fake_model(rnd))
    guard = ProfitGuard(db, {"enabled": True, "drempel_eur": 50, "terugval": 0.3})
    viol, stats = [], {"vragen": 0, "extra": 0, "instap": 0, "gesloten": 0, "winstbescherming": 0, "fouten": 0,
                       "max_tegelijk": 0, "max_risico": 0.0}
    open_pos, ticket, last_forced, asks_hour = [], 1000, None, {}
    losses = []
    start_i = bisect.bisect_left(m1_t, pd.Timestamp(start, tz="UTC").to_pydatetime())

    with mock.patch.object(ai_learning.threading, "Thread", SyncThread), \
            mock.patch("strategy.ai_trader.threading.Thread", SyncThread):
        for i in range(start_i, len(m1)):
            bar = m1[i]
            now = bar.open_utc + timedelta(minutes=1)           # moment waarop deze M1-candle gesloten is
            if i > start_i and bar.open_utc - m1[i - 1].open_utc > timedelta(hours=2):
                t = m1[i - 1].open_utc + timedelta(hours=1)     # markt dicht (weekend): de bot draait wel door
                while t < bar.open_utc:
                    try:
                        ai.learner.tick_any(t)
                    except Exception:
                        stats["fouten"] += 1
                        viol.append("I1 weekend " + traceback.format_exc(limit=4))
                    t += timedelta(hours=1)
            win = {k: v[:bisect.bisect_right(closes_at[k], now)] for k, v in tf.items()}
            try:
                # posities bijwerken / sluiten op SL of TP / winstbescherming
                still = []
                for pos in open_pos:
                    hit_sl = bar.low <= pos.sl if pos.side == "BUY" else bar.high >= pos.sl
                    hit_tp = bar.high >= pos.tp if pos.side == "BUY" else bar.low <= pos.tp
                    px = pos.sl if hit_sl else pos.tp if hit_tp else bar.close
                    prof = (px - pos.price_open) * (1 if pos.side == "BUY" else -1) * pos.volume * 100
                    pos = Position(pos.ticket, pos.side, pos.volume, pos.price_open, pos.sl, pos.tp, 1, pos.comment, prof)
                    closed = hit_sl or hit_tp
                    if not closed:
                        for p, why in guard.check([pos], m1[max(0, i - 299):i + 1], win["M5"][-300:], 1.10):
                            if net_eur(p, 1.10) < 50 or not m1_confirms(p, m1[max(0, i - 299):i + 1]) or "AI" not in p.comment:
                                viol.append(f"I6 winstbescherming {p.ticket} {why}")
                            stats["winstbescherming"] += 1
                            closed = True
                    if closed:
                        stats["gesloten"] += 1
                        guard.forget(pos.ticket)
                        res_r = (pos.profit or 0.0) / max(1e-9, abs(pos.price_open - pos.sl) * pos.volume * 100)
                        ai.trigger(now, {"poot": "AI", "richting": pos.side, "resultaat_r": res_r, "sluitreden": "naspeel"})
                        if res_r < 0:
                            losses.append(now)
                    else:
                        still.append(pos)
                open_pos = still
                stats["max_tegelijk"] = max(stats["max_tegelijk"], len(open_pos))
                # kijkmoment?
                if ai.should_ask(now):
                    forced = ai._forced_due(now)
                    if forced:
                        if last_forced and now - last_forced < timedelta(minutes=10):
                            viol.append(f"I4 extra vraag te snel {now}")
                        last_forced = now
                        stats["extra"] += 1
                    else:
                        key = now.replace(minute=0, second=0, microsecond=0)
                        asks_hour[key] = asks_hour.get(key, 0) + 1
                        if asks_hour[key] > 4:
                            viol.append(f"I4 >4 vaste vragen in uur {key}")
                    snap = build_snapshot(now, SimpleNamespace(bid=bar.close - 0.1, ask=bar.close + 0.1), win["H1"][-1000:],
                                          win["D1"][-400:], win["M15"][-300:], {"AI": open_pos[0]} if open_pos else {}, db,
                                          None, 0.2, win["M5"][-300:], open_pos)
                    json.dumps(snap, ensure_ascii=False)
                    if not REQUIRED <= set(snap):
                        viol.append(f"I7 marktbeeld mist {REQUIRED - set(snap)}")
                    if FORBIDDEN & set(snap):
                        viol.append(f"I7 marktbeeld bevat signalen {FORBIDDEN & set(snap)}")
                    ai.ask_async(now, snap)
                    stats["vragen"] += 1
                # besluit verwerken op de volgende candle (zelfde regels als de engine: max 5, samen max 6%)
                if ai.pending is not None:
                    sig = ai.evaluate(m1[max(0, i - 299):i + 1], open_pos)
                    if sig.action in ("BUY", "SELL"):
                        if abs(sig.entry_ref - sig.sl) < 0.005 * sig.entry_ref - 0.02:
                            viol.append(f"I9 stop kleiner dan 0,5% {now}")
                        if losses and now - losses[-1] < timedelta(minutes=59):
                            viol.append(f"I9 instap binnen afkoelperiode {now}")
                        if len(open_pos) >= 10:
                            viol.append(f"I3 AI gaf instap bij {len(open_pos)} posities {now}")
                        left = min(0.6, 6.0 - RiskManager.open_risk_pct(open_pos, EQUITY, SPEC))
                        if left >= 0.2:
                            vol, money, _ = RM.position_size(EQUITY, sig.entry_ref, sig.sl, SPEC, left)
                            full, _, _ = RM.position_size(EQUITY, sig.entry_ref, sig.sl, SPEC)
                            if vol:
                                if full and vol > full + 1e-9:
                                    viol.append(f"I8 positie groter dan normaal {vol} > {full}")
                                ticket += 1
                                open_pos.append(Position(ticket, sig.action, vol, sig.entry_ref, sig.sl, sig.tp, 1,
                                                         f"CGB-AI-{ticket:x}", 0.0))
                                stats["instap"] += 1
                                tot = RiskManager.open_risk_pct(open_pos, EQUITY, SPEC)
                                stats["max_risico"] = max(stats["max_risico"], tot)
                                if tot > 6.0 + 1e-6:
                                    viol.append(f"I8 AI-risico samen {tot:.2f}% > 6% {now}")
                                if RiskManager.open_risk_pct([open_pos[-1]], EQUITY, SPEC) > 0.6 + 1e-6:
                                    viol.append(f"I3 positie boven 0,6% {now}")
                                if len(open_pos) > 10:
                                    viol.append(f"I3 {len(open_pos)} AI-posities {now}")
                    elif sig.action == "CLOSE" and open_pos:
                        for p in open_pos:
                            guard.forget(p.ticket)
                        ai.trigger(now, {"poot": "AI", "richting": open_pos[0].side, "resultaat_r": None, "sluitreden": "AI"})
                        stats["gesloten"] += len(open_pos)
                        open_pos = []
                ai.learner.tick_open(now, win["M15"][-300:])
                ai.learner.tick_any(now)
            except Exception:
                stats["fouten"] += 1
                if stats["fouten"] <= 3:
                    viol.append("I1 " + traceback.format_exc(limit=4))

    # I2: elk uitgevoerd besluit binnen de codegrenzen
    for actie, prijs, sl, tp, conf in db.conn.execute(
            "SELECT actie, prijs, sl_afstand, tp_afstand, vertrouwen FROM ai_decisions WHERE status='instap'"):
        if actie not in ("BUY", "SELL") or conf < 0.6 or not (0.0025 * prijs - 1e-6 <= sl <= 0.008 * prijs + 1e-6) \
                or not (1.5 * sl - 1e-6 <= tp <= 5 * sl + 1e-6):
            viol.append(f"I2 instap buiten grenzen {actie} {prijs} {sl} {tp} {conf}")
    # I5: schaduwscores onafhankelijk nagerekend
    m15 = tf["M15"]
    rows = db.conn.execute("SELECT ts_utc, voorstel, prijs, sl_v, tp_v, schaduw_r FROM ai_decisions "
                           "WHERE schaduw_r IS NOT NULL").fetchall()
    for ts, side, prijs, sl, tp, r in rnd.sample(rows, min(60, len(rows))):
        t0 = pd.Timestamp(ts).to_pydatetime()
        exp = score(side, prijs, sl, tp, t0, m15, t0 + timedelta(days=5))
        if exp is None or abs(exp["r"] - r) > 1e-9:
            viol.append(f"I5 schaduwscore wijkt af {ts}: {r} vs {exp}")
    n_dec = db.conn.execute("SELECT COUNT(*) FROM ai_decisions").fetchone()[0]
    n_sc = len(rows)
    n_les = db.conn.execute("SELECT COUNT(*) FROM ai_lessen").fetchone()[0]
    n_wb = db.conn.execute("SELECT COUNT(*) FROM ai_werkboek").fetchone()[0]
    print(f"Naspeelperiode {start} .. {end}: {len(m1) - start_i} minuten")
    print(f"  besluiten {n_dec} (vaste vragen {stats['vragen'] - stats['extra']}, extra na sluiting {stats['extra']}), "
          f"instappen {stats['instap']}, gesloten {stats['gesloten']} (winstbescherming {stats['winstbescherming']})")
    print(f"  schaduwscores {n_sc}, lessen {n_les}, werkboekversies {n_wb}, Telegram-berichten {len(tg.sent)}")
    print(f"  max AI-posities tegelijk {stats['max_tegelijk']}, hoogste AI-risico samen {stats['max_risico']:.2f}%")
    print(f"  overtredingen: {len(viol)}")
    for v in viol[:15]:
        print("   -", v)
    return 1 if viol else 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
