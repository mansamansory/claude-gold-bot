# Ronde 23 — het AI-regelboek als VASTE tactiek, zonder AI (VOORAF vastgelegd 16-12-2026, vóór de eerste run)
Opdracht eigenaar 16-12 15:00 ('1 en 2 zijn voor nu goed'): (1) de regels zelf op 22 jaar historie toetsen,
(2) sequentieel toetsen van de live AI (zie research/prereg_ai_vooruit.md).
Script: research/ronde23_regelboek.py. Data goud + zilver M1 (Forex Tester) tot 2024-12-01. Splitsing ontwikkeling
2003–2014, validatie 2015–2019, test 2020–2024.

## Beslissen (elke 15 minuten, zoals de AI)
Op de open van elke M15-candle: kansenlijst exact zoals de bot hem berekent (strategy/ai_trader.opportunities met
marktstructuur m15/h1 uit strategy/marktstructuur.summary, niveaus en beweging uit H1; alleen gesloten candles).
Instap op de open van die M15-candle in de richting van de lijst met de meeste kansen (zie hypothesen).
Stop 'middel' = 0,5% van de prijs, doel 2× de stop (het meest gekozen AI-voorstel). Geen tijdslimiet.
Uitstap op stop/doel uit M15 high/low (bij twijfel binnen één candle eerst de stop; gat → slechtere open).

## Regels (gelijk aan de bot: R3–R7 + bestaande)
R3 max 3 open in dezelfde richting; R7 geen tegenpositie; max 10 open totaal; R4 ≥ 30 min tussen instappen;
R6 na −3 R gerealiseerd op een UTC-dag geen instappen meer die dag; 60 min afkoelen na een stop; na 3 stops op rij
in één richting die richting 4 uur dicht. Kosten 0,32/3650 × prijs per trade, swap per nacht (woensdag 3×).
R5 (spread) en de nieuws-blackout worden niet nagebootst (vaste kosten in de plaats).

## Hypothesen (2; teller +2) — de score (R1) vervangen door het aantal kansen
- H23A: ≥ 1 kans in de richting én meer kansen dan de andere kant.
- H23B: ≥ 2 kansen in de richting én minstens 2 meer dan de andere kant (strenger).

## Criterium
Route A (vereiste t van de teller) of route B (ontw t ≥ 2,58, val t ≥ 1,65, test t ≥ 1,65), én zilver (bruto) gem > 0.
Slaagt een variant niet, dan hebben de REGELS zelf geen aangetoonde voorsprong; de vooruit-meting van de AI (punt 2)
laat dan zien of de AI er met zijn scores iets aan toevoegt.
