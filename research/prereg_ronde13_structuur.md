# Pre-registratie ronde 13 — marktstructuur (BOS-terugval en uitputting+CHoCH), vastgelegd 15-12-2026

Aanleiding: vragen eigenaar 15-12 ("leer break of structures …", "leer herkennen wanneer buy/sell-candles te zwak zijn
… indicatie voor omslag"). Eerdere verwante tests (SMC sweep+CHoCH+FVG, 12 candlepatronen, climax-omkeer) vielen af;
deze twee regels zijn nieuw. Definities = strategy/marktstructuur.py (swing = fractal k=2; HH/HL/LH/LL uit de
laatste twee bevestigde swings; BOS/CHoCH = slot voorbij de laatste bevestigde swing-top/-bodem, vorige candle nog
niet; candlekracht/verzwakking zoals in de module). Script: research/ronde13_structuur.py (gecommit vóór de run).

## H13A — BOS mee met de H1-trend (M15)
- H1-structuur OP (HH+HL) en op M15 een BOS_OP → BUY bij de open van de volgende M15-candle. Spiegelbeeld voor NEER.
- Stop: net voorbij de laatste bevestigde M15-swing-bodem (BUY) / -top (SELL). Alleen als de stop 0,25%–0,8% van
  de prijs is (anders geen trade). Doel 2R. Uitstap op stop/doel (zelfde candle beide → stop), anders na 24 uur.
- Geen instap za/zo, vr ≥ 12:00 NY, en 16:00–18:00 NY. Eén trade tegelijk per hypothese.

## H13B — Uitputting + CHoCH (omslag, M15)
- De M15-candle vóór de breuk toont verzwakking in de lopende richting (candle_strength over 6 candles:
  richting OP/NEER en verzwakking = waar), en de huidige candle maakt een CHoCH TEGEN die richting →
  instap in de NIEUWE richting bij de open van de volgende M15-candle.
- Stop: voorbij het uiterste van de laatste 12 M15-candles (top bij SELL, bodem bij BUY), 0,25%–0,8% anders geen
  trade. Doel 2R, uitstap na 24 uur, zelfde tijdfilters, één trade tegelijk.

## Kosten en toets
- Kosten 0,32/3650 × prijs per trade; swap per nacht (17:00 NY, ma–vr; woensdag 3×): long −0,766, short +0,251
  per 3650 × prijs. Uitkomst in R.
- Data Forex Tester M1 XAUUSD 2003-05 … 2026-10 → M15/H1. Ontwikkeling 2003–14, validatie 2015–19, test 2020–24,
  2025–26 alleen informatief.
- Geslaagd = gem R > 0 met t ≥ vereiste t (teller, na registratie van deze 2) in ontwikkeling, én gem R > 0 in
  validatie en test. Telt als 2 hypothesen. Uitkomst gaat in STRATEGIE_CATALOGUS, ongeacht de uitslag.
