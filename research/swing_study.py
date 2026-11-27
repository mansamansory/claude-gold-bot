"""Route 2 — trendvolgen over meerdere dagen op XAUUSD D1 (met eigenaar afgesproken onderzoek).

Twee VOORAF vastgelegde, klassieke regels (geen tuning):
A. DONCHIAN 55/20: close boven hoogste high van de vorige 55 dagen → LONG; onder laagste low → SHORT.
   Uit: close onder de laagste low (long) / boven hoogste high (short) van de vorige 20 dagen,
   of initiële stop 2×ATR(20). Risico-eenheid R = 2×ATR bij instap.
B. TIJDREEKS-MOMENTUM: aan het eind van elke maand: 63-daags rendement > 0 → LONG, anders SHORT,
   vasthouden tot het volgende maandeinde, noodstop 3×ATR(20). R = 2×ATR bij instap (vergelijkbaar met A).
Kosten: spread+slippage+commissie 0,32 USD/oz per trade; SWAP per nacht (Pepperstone XAUUSD):
long −76,6 punten = −0,766 USD/oz, short +25,09 punten = +0,251 USD/oz; woensdagnacht 3×.
Instap/uitstap op de OPEN van de volgende dag na het signaal (geen look-ahead).
Split chronologisch 60/20/20. Gerapporteerd per richting, omdat goud langdurig steeg.
Gebruik: python -m research.swing_study data/history_XAUUSD_D1.csv  [--relatief voor andere markten]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

COST = 0.32
SWAP_LONG, SWAP_SHORT = -0.766, +0.251
RELATIEF = False   # --relatief: kosten en swap als fractie van de goudprijs (REF_PX), voor robuustheid op andere markten
REF_PX = 3650.0


def load_d1(path: str) -> pd.DataFrame:
    d = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    # laatste dag weglaten als die nog niet afgerond is (alleen afgeronde candles)
    if len(d) and d.index[-1] + pd.Timedelta(hours=23) > pd.Timestamp.now(tz="UTC"):
        d = d.iloc[:-1]
    return d[["open", "high", "low", "close"]]


def atr(d: pd.DataFrame, n=20) -> pd.Series:
    pc = d.close.shift(1)
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def nights(d_idx, i_in, i_out) -> float:
    """Aantal swapnachten tussen instap-dag en uitstap-dag; woensdag telt 3×."""
    tot = 0
    for k in range(i_in, i_out):
        wd = d_idx[k].tz_convert("America/New_York").weekday() if d_idx[k].tzinfo else d_idx[k].weekday()
        tot += 3 if wd == 2 else 1
    return tot


def run_donchian(d: pd.DataFrame) -> list[dict]:
    a = atr(d)
    hi55, lo55 = d.high.rolling(55).max().shift(1), d.low.rolling(55).min().shift(1)
    hi20, lo20 = d.high.rolling(20).max().shift(1), d.low.rolling(20).min().shift(1)
    o, h, l, c = d.open.values, d.high.values, d.low.values, d.close.values
    trades, pos = [], None
    for i in range(60, len(d) - 1):
        if pos is None:
            side = 1 if c[i] > hi55.iloc[i] else -1 if c[i] < lo55.iloc[i] else 0
            if side and not math.isnan(a.iloc[i]):
                e = o[i + 1]
                pos = dict(side=side, i=i + 1, entry=e, stop=e - side * 2 * a.iloc[i], R=2 * a.iloc[i])
            continue
        s = pos["side"]
        exit_px, j = None, None
        if (s > 0 and l[i] <= pos["stop"]) or (s < 0 and h[i] >= pos["stop"]):
            exit_px, j = (min(pos["stop"], o[i]) if s > 0 else max(pos["stop"], o[i])), i
        elif (s > 0 and c[i] < lo20.iloc[i]) or (s < 0 and c[i] > hi20.iloc[i]):
            exit_px, j = o[i + 1], i + 1
        if exit_px is not None:
            trades.append(_close(d, pos, exit_px, j))
            pos = None
    return trades


def run_tsmom(d: pd.DataFrame) -> list[dict]:
    a = atr(d)
    ret63 = d.close / d.close.shift(63) - 1
    month = d.index.tz_convert("America/New_York").month if d.index.tz is not None else d.index.month
    ends = [i for i in range(len(d) - 1) if month[i] != month[i + 1]]
    o, h, l = d.open.values, d.high.values, d.low.values
    trades = []
    for k in range(len(ends) - 1):
        i, nxt = ends[k], ends[k + 1]
        if i < 70 or math.isnan(ret63.iloc[i]) or math.isnan(a.iloc[i]):
            continue
        side = 1 if ret63.iloc[i] > 0 else -1
        e = o[i + 1]
        pos = dict(side=side, i=i + 1, entry=e, stop=e - side * 3 * a.iloc[i], R=2 * a.iloc[i])
        exit_px, j = o[nxt + 1] if nxt + 1 < len(d) else d.close.values[nxt], nxt + 1
        for t in range(i + 1, nxt + 1):
            if (side > 0 and l[t] <= pos["stop"]) or (side < 0 and h[t] >= pos["stop"]):
                exit_px, j = (min(pos["stop"], o[t]) if side > 0 else max(pos["stop"], o[t])), t
                break
        trades.append(_close(d, pos, exit_px, min(j, len(d) - 1)))
    return trades


def _close(d, pos, exit_px, j) -> dict:
    s = pos["side"]
    n = nights(d.index, pos["i"], j)
    swap = n * (SWAP_LONG if s > 0 else SWAP_SHORT)
    if RELATIEF:  # andere markt (zilver): kosten/swap meeschalen met de prijs (indicatief)
        f = pos["entry"] / REF_PX
        swap *= f
        usd = s * (exit_px - pos["entry"]) - COST * f + swap
    else:
        usd = s * (exit_px - pos["entry"]) - COST + swap
    return {"side": "LONG" if s > 0 else "SHORT", "in": str(d.index[pos["i"]].date()), "out": str(d.index[j].date()),
            "nights": n, "swap_usd": round(swap, 2), "R": round(usd / pos["R"], 3)}


def summ(tr: list[dict]) -> dict:
    if not tr:
        return {"trades": 0}
    r = np.array([t["R"] for t in tr])
    gw, gl = r[r > 0].sum(), -r[r <= 0].sum()
    eq = np.cumsum(r)
    tval = r.mean() / (r.std(ddof=1) / math.sqrt(len(r))) if len(r) > 1 and r.std(ddof=1) else 0
    return {"trades": len(r), "winrate": round(float((r > 0).mean() * 100), 1), "gem_R": round(float(r.mean()), 3),
            "totaal_R": round(float(r.sum()), 1), "PF": round(float(gw / gl), 2) if gl else None,
            "maxDD_R": round(float((np.maximum.accumulate(eq) - eq).max()), 1), "t": round(float(tval), 2),
            "swap_usd_totaal": round(sum(t["swap_usd"] for t in tr), 1)}


def main():
    global RELATIEF
    RELATIEF = "--relatief" in sys.argv
    if "--geen-swap" in sys.argv:  # gevoeligheidsanalyse: alleen ter vergelijking, niet realistisch
        global SWAP_LONG, SWAP_SHORT
        SWAP_LONG = SWAP_SHORT = 0.0
    d = load_d1(sys.argv[1])
    n = len(d)
    cut1, cut2 = d.index[int(n * .6)], d.index[int(n * .8)]
    out = {"data": [str(d.index[0].date()), str(d.index[-1].date()), n],
           "grenzen": [str(cut1.date()), str(cut2.date())]}
    for name, fn in (("A_donchian_55_20", run_donchian), ("B_tsmom_63d_maand", run_tsmom)):
        tr = fn(d)
        out[name] = {}
        for part, lo, hi in (("ontwikkeling", d.index[0], cut1), ("validatie", cut1, cut2), ("test", cut2, d.index[-1])):
            sel = [t for t in tr if lo <= pd.Timestamp(t["in"], tz=d.index.tz) < hi or (part == "test" and pd.Timestamp(t["in"], tz=d.index.tz) >= cut2)]
            out[name][part] = {"alle": summ(sel), "LONG": summ([t for t in sel if t["side"] == "LONG"]),
                               "SHORT": summ([t for t in sel if t["side"] == "SHORT"])}
    # basislijn: kopen en vasthouden per deel, in USD/oz incl. swap
    for part, lo, hi in (("ontwikkeling", 0, int(n * .6)), ("validatie", int(n * .6), int(n * .8)), ("test", int(n * .8), n - 1)):
        px = d.close.values
        out.setdefault("basis_kopen_en_houden_usd_per_oz", {})[part] = round(float(px[hi] - px[lo] + (hi - lo) * SWAP_LONG * 5 / 7), 1)
    Path("reports").mkdir(exist_ok=True)
    naam = Path(sys.argv[1]).stem.replace("history_", "") + "".join(
        "_" + a.strip("-") for a in sys.argv[2:] if a.startswith("--"))
    Path(f"reports/swing_study_{naam}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
