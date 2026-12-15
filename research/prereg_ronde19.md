# Ronde 19 — tijdframe-raster (VOORAF vastgelegd 15-12-2026, vóór de eerste run)
Aanleiding: eigenaar 15-12 14:59 ("onderzoek elk tijdframe, alle behulpzame informatie"). Script research/ronde19.py.
Raster: 6 tijdframes (M5, M15, M30, H1, H4, D1) × 3 signaalfamilies × 2 richtingen (mee / tegen) = 36 hypothesen
(teller +36). Per candle i (afgesloten), instap op de open van candle i+1, uit op de open van candle i+5 (4 candles
vasthouden). Om overlap te voorkomen alleen candles i met i mod 4 = 0. Kosten 0,32/3650 × prijs; swap per nacht.
- MOM: richting = teken van het rendement over de laatste 12 candles.
- RANGE: positie van het slot in de 12-candle-range; > 0,9 → +1, < 0,1 → −1.
- GROOT: body > 2 × ATR14 → richting van de body.
'mee' = in de signaalrichting, 'tegen' = omgekeerd.
Criterium per cel: route B (ontw t ≥ 2,58, val t ≥ 1,65, test t ≥ 1,65) — route A mag ook (vereiste t na +36) —
plus zilver bruto (zelfde regel) gem > 0. Bij 36 cellen is de kans op één valse winnaar via route B ≈ 0,05%.
