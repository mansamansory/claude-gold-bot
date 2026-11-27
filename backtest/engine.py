"""Chronologische backtest op M1-data — gebruikt EXACT dezelfde strategie- en risicocode als live.

Uitvoeringsmodel (conservatief):
* Signaal op de close van een afgeronde M1-candle; entry op de OPEN van de volgende candle.
* MT5-candles zijn bid-prijzen. BUY opent op ask (= bid + spread) en sluit op bid; SELL omgekeerd.
* Slippage tegen ons bij entry; commissie per lot (round-turn).
* Worden SL en TP in dezelfde candle geraakt, dan telt de SL (slechtste geval).
* Dagelijkse verlieslimiet en max trades per dag per UTC-dag, zoals live.

Start:  python -m backtest.engine data/history_XAUUSD_M1.csv
"""
from __future__ import annotations

import bisect
import csv
import json
import sys
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from core.config import ROOT
from core.metrics import format_summary, summarize
from core.models import BUY, CLOSE, SELL, Candle
from core.timeutil import iso, ny_close_offset, parse_iso
from mt5.sim_adapter import DEFAULT_SPEC
from risk.risk_manager import RiskManager
from strategy.factory import make_strategy

WINDOW = 300  # zelfde vensterlengte als de live engine


def load_csv(path: Path) -> list[Candle]:
    with path.open(encoding="utf-8") as f:
        return [Candle(parse_iso(r["open_utc"]), float(r["open"]), float(r["high"]), float(r["low"]),
                       float(r["close"]), int(float(r.get("tick_volume", 0) or 0))) for r in csv.DictReader(f)]


def resample(m1: list[Candle], seconds: int) -> list[Candle]:
    out: list[Candle] = []
    cur_key, o, h, l, c, v, start = None, 0, 0, 0, 0, 0, None
    for x in m1:
        ts = int(x.open_utc.timestamp())
        key = ts - ts % seconds
        if key != cur_key:
            if cur_key is not None:
                out.append(Candle(start, o, h, l, c, v))
            cur_key, start = key, x.open_utc - timedelta(seconds=ts - key)
            o, h, l, c, v = x.open, x.high, x.low, x.close, x.tick_volume
        else:
            h, l, c, v = max(h, x.high), min(l, x.low), x.close, v + x.tick_volume
    if cur_key is not None:
        out.append(Candle(start, o, h, l, c, v))
    return out


@dataclass
class Open:
    side: str
    entry: float
    sl: float
    tp: float
    volume: float
    open_utc: object


def run(m1: list[Candle], cfg: dict, spec=DEFAULT_SPEC) -> dict:
    bt, strat, risk = cfg["backtest"], make_strategy(cfg["strategy"]), RiskManager(cfg["risk"])
    spread = bt["spread_points"] * spec.point
    slip = bt["slippage_points"] * spec.point
    m5, m15 = resample(m1, 300), resample(m1, 900)
    m5_close = [c.open_utc + timedelta(seconds=300) for c in m5]
    m15_close = [c.open_utc + timedelta(seconds=900) for c in m15]
    equity = bt["start_equity"]
    pos: Open | None = None
    pending = None  # (action, sig) uit te voeren op volgende open
    trades: list[dict] = []
    day, day_start, day_trades = None, equity, 0

    swap_acc = 0.0

    def server_day(t):
        return (t + timedelta(seconds=ny_close_offset(t))).date()

    def close(price: float, when, reason: str):
        nonlocal equity, pos, swap_acc
        sign = 1 if pos.side == BUY else -1
        gross = sign * (price - pos.entry) / spec.tick_size * spec.tick_value * pos.volume
        net = gross - bt["commission_per_lot_roundturn"] * pos.volume + swap_acc
        swap_acc = 0.0
        equity += net
        trades.append(dict(side=pos.side, open_utc=iso(pos.open_utc), close_utc=iso(when),
                           entry=pos.entry, exit=price, volume=pos.volume, net=round(net, 2), reason=reason,
                           swap=round(net - gross + bt["commission_per_lot_roundturn"] * pos.volume, 2)))
        pos = None

    prev_sday = None
    for i in range(len(m1)):
        bar = m1[i]
        sday = server_day(bar.open_utc)
        if pos and prev_sday is not None and sday != prev_sday:
            # rollover (servermiddernacht = 17:00 New York): swap in punten per lot, woensdag 3x
            pts = bt["swap_long_points"] if pos.side == BUY else bt["swap_short_points"]
            mult = 3 if prev_sday.weekday() == 2 else 1
            swap_acc += pts * spec.point * spec.contract_size * pos.volume * mult
        prev_sday = sday
        if bar.open_utc.date() != day:
            day, day_start, day_trades = bar.open_utc.date(), equity, 0
        # 1) wachtende actie uitvoeren op de open van deze candle
        if pending:
            action, sig = pending
            pending = None
            if action == CLOSE and pos:
                close(bar.open if pos.side == BUY else bar.open + spread, bar.open_utc, "SIGNAAL")
            elif action in (BUY, SELL) and pos is None:
                entry = bar.open + spread + slip if action == BUY else bar.open - slip
                sl_d, tp_d = abs(sig.entry_ref - sig.sl), abs(sig.tp - sig.entry_ref)
                sl = entry - sl_d if action == BUY else entry + sl_d
                tp = entry + tp_d if action == BUY else entry - tp_d
                vol, _, _ = risk.position_size(equity, entry, sl, spec)
                if vol:
                    pos = Open(action, entry, sl, tp, vol, bar.open_utc)
                    day_trades += 1
        # 2) SL/TP binnen deze candle (SL eerst = conservatief)
        if pos:
            if pos.side == BUY:
                if bar.low <= pos.sl:
                    close(min(pos.sl, bar.open), bar.open_utc, "SL")
                elif bar.high >= pos.tp:
                    close(pos.tp, bar.open_utc, "TP")
            else:
                if bar.high + spread >= pos.sl:
                    close(max(pos.sl, bar.open + spread), bar.open_utc, "SL")
                elif bar.low + spread <= pos.tp:
                    close(pos.tp, bar.open_utc, "TP")
        # 3) evalueren op de close van deze (nu afgeronde) candle
        if i + 1 < WINDOW:
            continue
        t_closed = bar.open_utc + timedelta(seconds=60)
        j5 = bisect.bisect_right(m5_close, t_closed)
        j15 = bisect.bisect_right(m15_close, t_closed)
        sig = strat.evaluate(m1[i + 1 - WINDOW:i + 1], m5[max(0, j5 - WINDOW):j5],
                             m15[max(0, j15 - WINDOW):j15], pos.side if pos else None)
        if sig.action == CLOSE:
            pending = (CLOSE, sig)
        elif sig.action in (BUY, SELL) and pos is None:
            daily_loss = max(0.0, (day_start - equity) / day_start * 100)
            if daily_loss < cfg["risk"]["max_daily_loss_pct"] and day_trades < cfg["risk"]["max_trades_per_day"]:
                pending = (sig.action, sig)
    if pos:
        close(m1[-1].close if pos.side == BUY else m1[-1].close + spread, m1[-1].open_utc, "EINDE DATA")
    return {"summary": summarize([t["net"] for t in trades], bt["start_equity"]), "trades": trades,
            "period": [iso(m1[0].open_utc), iso(m1[-1].open_utc)] if m1 else None}


def run_split(m1: list[Candle], cfg: dict, parts=("ontwikkeling", "validatie", "test")) -> dict:
    """Chronologische 60/20/20-verdeling. Parameters mogen NOOIT op de testperiode worden afgestemd."""
    n = len(m1)
    parts_ = {"ontwikkeling": m1[:int(n * .6)], "validatie": m1[int(n * .6):int(n * .8)],
             "test": m1[int(n * .8):]}
    return {k: run(v, cfg) for k, v in parts_.items() if len(v) > WINDOW and k in parts}


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "history_XAUUSD_M1.csv"
    parts = sys.argv[2].split(",") if len(sys.argv) > 2 else ["ontwikkeling", "validatie", "test"]
    cfg = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    m1 = load_csv(path)
    res = run_split(m1, cfg, parts)
    report = []
    for name, r in res.items():
        report.append(format_summary(r["summary"], f"[{name}] {r['period'][0]} → {r['period'][1]}"))
    text = f"BACKTEST {cfg['strategy']['name']} (simulatie, geen bewijs van toekomstige resultaten)\n\n" + "\n\n".join(report)
    print(text)
    out = ROOT / "reports" / "backtest_latest.json"
    out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(f"\nDetails: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
