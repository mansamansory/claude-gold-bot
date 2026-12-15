"""Marktstructuur en candlekracht — rekenwerk dat het (kleine) AI-model niet zelf betrouwbaar kan doen.

Begrippen (uitleg + wat ons eigen onderzoek erover zegt: docs/TRADING_BEGRIPPEN.md):
- swing high/low: een top/bodem met aan beide kanten k candles die lager/hoger blijven (fractal);
- structuur: HH/HL (hogere toppen/bodems = opwaarts), LH/LL (lagere = neerwaarts);
- BOS (break of structure): slot voorbij de laatste swing IN de richting van de structuur (trend gaat door);
- CHoCH (change of character): slot voorbij de laatste swing TEGEN de structuur in (eerste teken van omslag);
- sweep (liquiditeit pakken): lont voorbij een vorige swing, maar slot er weer binnen;
- FVG (fair value gap): gat tussen candle 1 en 3 dat candle 2 niet overlapt;
- candlekracht: bodygrootte t.o.v. de range, krimpende bodies in de bewegingsrichting en lonten ertegenin
  → 'verzwakking' = de kopers/verkopers raken op (mogelijke omslag, GEEN zekerheid).

Alles werkt alleen op GESLOTEN candles en kijkt nooit vooruit (getest in tests/test_marktstructuur.py).
Ons onderzoek: losse SMC-regels (sweep+CHoCH+FVG) en candlepatronen hadden geen voorsprong na kosten
(STRATEGIE_CATALOGUS); daarom is dit CONTEXT voor de AI en voor de winstbescherming, geen zelfstandige strategie.
"""
from __future__ import annotations

UP, DOWN, NONE = "OP", "NEER", "GEEN"


def swings(c, k: int = 2) -> list[tuple[int, float, str]]:
    """Bevestigde swings: (index, prijs, 'H'|'L'). De laatste k candles kunnen nog geen swing zijn (geen vooruitkijken)."""
    out = []
    for i in range(k, len(c) - k):
        hi, lo = c[i].high, c[i].low
        if all(hi > c[j].high for j in range(i - k, i)) and all(hi >= c[j].high for j in range(i + 1, i + k + 1)):
            out.append((i, hi, "H"))
        if all(lo < c[j].low for j in range(i - k, i)) and all(lo <= c[j].low for j in range(i + 1, i + k + 1)):
            out.append((i, lo, "L"))
    return out


def structure(c, k: int = 2) -> dict:
    """Trend volgens de laatste twee swing-toppen en -bodems + BOS/CHoCH van de laatste gesloten candle."""
    sw = swings(c, k)
    highs = [s for s in sw if s[2] == "H"]
    lows = [s for s in sw if s[2] == "L"]
    res = {"trend": NONE, "laatste_top": None, "laatste_bodem": None, "breuk": None, "labels": []}
    if highs:
        res["laatste_top"] = round(highs[-1][1], 2)
    if lows:
        res["laatste_bodem"] = round(lows[-1][1], 2)
    if len(highs) >= 2 and len(lows) >= 2:
        hh, hl = highs[-1][1] > highs[-2][1], lows[-1][1] > lows[-2][1]
        res["labels"] = ["HH" if hh else "LH", "HL" if hl else "LL"]
        if hh and hl:
            res["trend"] = UP
        elif not hh and not hl:
            res["trend"] = DOWN
    if not c or not highs or not lows:
        return res
    last = c[-1]
    # breuk alleen als DEZE candle het niveau doorbreekt (de vorige sloot er nog niet voorbij)
    prev_close = c[-2].close if len(c) >= 2 else last.close
    up_break = last.close > highs[-1][1] and prev_close <= highs[-1][1] and highs[-1][0] < len(c) - 1
    dn_break = last.close < lows[-1][1] and prev_close >= lows[-1][1] and lows[-1][0] < len(c) - 1
    if up_break:
        res["breuk"] = "BOS_OP" if res["trend"] == UP else "CHOCH_OP"
    elif dn_break:
        res["breuk"] = "BOS_NEER" if res["trend"] == DOWN else "CHOCH_NEER"
    return res


def sweep(c, k: int = 2) -> str | None:
    """Laatste candle prikt door de vorige swing-top/-bodem maar sluit er weer binnen."""
    if len(c) < 2 * k + 3:
        return None
    sw = swings(c[:-1], k)
    last = c[-1]
    highs = [s for s in sw if s[2] == "H"]
    lows = [s for s in sw if s[2] == "L"]
    if highs and last.high > highs[-1][1] and last.close < highs[-1][1]:
        return "SWEEP_TOP"          # stops boven de top gepakt → bearish teken
    if lows and last.low < lows[-1][1] and last.close > lows[-1][1]:
        return "SWEEP_BODEM"        # stops onder de bodem gepakt → bullish teken
    return None


def fvgs(c, lookback: int = 20) -> list[dict]:
    """Open (nog niet opgevulde) fair value gaps in de laatste `lookback` candles."""
    out = []
    n = len(c)
    for i in range(max(2, n - lookback), n):
        a, b = c[i - 2], c[i]
        if b.low > a.high:
            gap = {"soort": "OP", "van": round(a.high, 2), "tot": round(b.low, 2)}
            filled = any(x.low <= a.high for x in c[i + 1:])
        elif b.high < a.low:
            gap = {"soort": "NEER", "van": round(b.high, 2), "tot": round(a.low, 2)}
            filled = any(x.high >= a.low for x in c[i + 1:])
        else:
            continue
        if not filled:
            out.append(gap)
    return out[-3:]


def _body(x) -> float:
    return abs(x.close - x.open)


def candle_strength(c, n: int = 6) -> dict:
    """Kracht van de laatste beweging. richting = netto richting van de laatste n candles.
    verzwakking = (a) bodies in de bewegingsrichting krimpen (gem. laatste 3 < 60% van de 3 ervoor), of
    (b) de laatste candle heeft een lont tegen de richting die ≥ 2× de body is (afwijzing), of
    (c) de laatste candle sluit tegen de richting in na ≥ 3 candles mee."""
    if len(c) < n:
        return {"richting": NONE, "verzwakking": False, "redenen": []}
    w = c[-n:]
    direction = UP if w[-1].close > w[0].open else DOWN if w[-1].close < w[0].open else NONE
    reasons = []
    first, second = w[: n // 2], w[n // 2:]
    b1 = sum(_body(x) for x in first) / len(first)
    b2 = sum(_body(x) for x in second) / len(second)
    if direction != NONE and b1 > 0 and b2 < 0.6 * b1:
        reasons.append("bodies krimpen")
    last = w[-1]
    rng = max(last.high - last.low, 1e-9)
    upper = last.high - max(last.open, last.close)
    lower = min(last.open, last.close) - last.low
    body = _body(last)
    if direction == UP and upper >= 2 * max(body, 0.05 * rng):
        reasons.append("lont boven (afwijzing)")
    if direction == DOWN and lower >= 2 * max(body, 0.05 * rng):
        reasons.append("lont onder (afwijzing)")
    with_move = sum(1 for x in w[:-1] if (x.close > x.open) == (direction == UP)) if direction != NONE else 0
    if direction == UP and last.close < last.open and with_move >= 3:
        reasons.append("rode candle na stijging")
    if direction == DOWN and last.close > last.open and with_move >= 3:
        reasons.append("groene candle na daling")
    return {"richting": direction, "verzwakking": bool(reasons), "redenen": reasons,
            "body_pct_laatste": round(100 * body / rng), "body_trend": round(b2 / b1, 2) if b1 > 0 else None}


def summary(m5=None, m15=None, h1=None) -> dict:
    """Compact blok voor het AI-marktbeeld."""
    out = {}
    for name, c in (("m5", m5), ("m15", m15), ("h1", h1)):
        if c and len(c) >= 30:
            seg = c[-120:]
            st = structure(seg)
            out[name] = {"structuur": st["trend"], "labels": st["labels"], "breuk": st["breuk"],
                         "laatste_top": st["laatste_top"], "laatste_bodem": st["laatste_bodem"],
                         "sweep": sweep(seg), "open_fvg": fvgs(seg), "candlekracht": candle_strength(seg)}
    return out
