"""Kleine candlestick-grafiek als PNG, alleen met de standaardbibliotheek (zlib + struct).

Gebruikt door /grafiek in Telegram. Geen matplotlib of Pillow nodig op de pc.
"""
from __future__ import annotations

import struct
import zlib

BG = (17, 19, 23)
GRID = (34, 38, 45)
TXT = (156, 156, 156)
UP = (10, 172, 35)
DN = (220, 60, 61)
GOLD = (212, 167, 44)
WHITE = (231, 231, 231)
BLUE = (66, 133, 244)

# 3x5-cijferfont (elke rij 3 bits) voor de prijsas
_FONT = {
    "0": [7, 5, 5, 5, 7], "1": [2, 6, 2, 2, 7], "2": [7, 1, 7, 4, 7], "3": [7, 1, 7, 1, 7],
    "4": [5, 5, 7, 1, 1], "5": [7, 4, 7, 1, 7], "6": [7, 4, 7, 5, 7], "7": [7, 1, 1, 1, 1],
    "8": [7, 5, 7, 5, 7], "9": [7, 5, 7, 1, 7], ".": [0, 0, 0, 0, 2], ":": [0, 2, 0, 2, 0],
    "-": [0, 0, 7, 0, 0], " ": [0, 0, 0, 0, 0],
}


class Canvas:
    def __init__(self, w: int, h: int, bg=BG):
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))

    def set(self, x: int, y: int, c) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def rect(self, x0: int, y0: int, x1: int, y1: int, c) -> None:
        x0, x1 = sorted((max(0, x0), min(self.w - 1, x1)))
        y0, y1 = sorted((max(0, y0), min(self.h - 1, y1)))
        row = bytes(c) * (x1 - x0 + 1)
        for y in range(y0, y1 + 1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def hline(self, x0: int, x1: int, y: int, c, dash: int = 0) -> None:
        for x in range(x0, x1 + 1):
            if not dash or (x // dash) % 2 == 0:
                self.set(x, y, c)

    def text(self, x: int, y: int, s: str, c, scale: int = 2) -> None:
        for ch in s:
            rows = _FONT.get(ch, _FONT[" "])
            for ry, bits in enumerate(rows):
                for rx in range(3):
                    if bits & (4 >> rx):
                        self.rect(x + rx * scale, y + ry * scale, x + rx * scale + scale - 1, y + ry * scale + scale - 1, c)
            x += 4 * scale

    def triangle(self, cx: int, cy: int, size: int, c, up: bool) -> None:
        for k in range(size):
            y = cy + (k if up else -k)
            self.hline(cx - k, cx + k, y, c)

    def png(self) -> bytes:
        raw = b"".join(b"\x00" + bytes(self.px[y * self.w * 3:(y + 1) * self.w * 3]) for y in range(self.h))

        def chunk(t: bytes, d: bytes) -> bytes:
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def render(candles, levels=(), markers=(), w: int = 900, h: int = 500) -> bytes:
    """candles: objecten met open/high/low/close (+ open_utc).
    levels: (prijs, kleur, gestreept) — bijv. positie-instap, SL, TP.
    markers: (index in candles, prijs, kleur, omhoog) — signalen."""
    cv = Canvas(w, h)
    if not candles:
        return cv.png()
    axis_w, top, bot = 92, 14, 18
    pw, ph = w - axis_w, h - top - bot
    prices = [c.high for c in candles] + [c.low for c in candles] + [lv[0] for lv in levels if lv[0]]
    lo, hi = min(prices), max(prices)
    pad = (hi - lo) * 0.04 or 1.0
    lo, hi = lo - pad, hi + pad
    y = lambda v: int(top + (hi - v) / (hi - lo) * ph)
    for k in range(6):                                   # rasterlijnen + prijsas
        v = hi - (hi - lo) * k / 5
        cv.hline(0, pw - 1, y(v), GRID)
        cv.text(pw + 8, y(v) - 5, f"{v:.2f}", TXT)
    n = len(candles)
    bw = pw / n
    body = max(1, int(bw * 0.7))
    for i, c in enumerate(candles):
        cx = int(i * bw + bw / 2)
        col = UP if c.close >= c.open else DN
        cv.rect(cx, y(c.high), cx, y(c.low), col)
        cv.rect(cx - body // 2, y(max(c.open, c.close)), cx - body // 2 + body - 1, y(min(c.open, c.close)), col)
    for price, col, dashed in levels:
        if price:
            cv.hline(0, pw - 1, y(price), col, dash=6 if dashed else 0)
    for idx, price, col, up in markers:
        if 0 <= idx < n:
            cx = int(idx * bw + bw / 2)
            c = candles[idx]
            cv.triangle(cx, y(c.low) + 6 if up else y(c.high) - 6, 7, col, up)
    last = candles[-1].close                              # laatste koers als label
    cv.rect(pw + 2, y(last) - 8, w - 2, y(last) + 8, GOLD)
    cv.text(pw + 8, y(last) - 5, f"{last:.2f}", BG)
    cv.hline(0, pw - 1, y(last), GOLD, dash=3)
    return cv.png()
