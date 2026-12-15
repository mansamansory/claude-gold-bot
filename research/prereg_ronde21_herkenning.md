# Ronde 21 — herkenningsmechanismen (VOORAF vastgelegd 15-12-2026, vóór de eerste run)
Aanleiding: eigenaar 15-12 19:54 ("ga verder met zoeken naar bronnen voor herkenningsmechanismen").
Script: research/ronde21_herkenning.py. Data: goud M1 (Forex Tester) tot 2024-12-01, gebundeld naar H1 en H4.
Splitsing: ontwikkeling 2003–2014, validatie 2015–2019, test 2020–2024 (kluis 2025–26 blijft dicht).
Kosten 0,32/3650 × prijs per trade, swap per nacht (woensdag 3×). Instap op de open van candle t+1, uit op de
open van candle t+9 (8 candles vasthouden), tenzij hieronder anders.

## Bronnen
- Lo, Mamaysky & Wang (2000), *Foundations of Technical Analysis*, Journal of Finance 55: automatische
  herkenning van grafiekvormen met kernel-regressie (hoofd-schouders, driehoeken, rechthoeken, verbredingen).
- Jiang, Kelly & Xiu (2023), *(Re-)Imag(in)ing Price Trends*, Journal of Finance 78: een netwerk leert zelf welke
  grafiekbeelden voorspellend zijn.
- Fernández-Rodríguez, Sosvilla-Rivero e.a. (FEDEA 2002): 'naaste-buren'/analoge voorspelling op wisselkoersen.

## H21A — grafiekvormen volgens Lo-Mamaysky-Wang (8 vormen × H1/H4 = 16 hypothesen)
Per candle t: venster van de 35 candles t-37 … t-3 (vertraging 3, zoals LMW), afgesmoothd met een Gauss-kernel,
vaste bandbreedte h = 1,5 candle. Lokale extremen van de gladde lijn, teruggezet naar het echte hoog/laag binnen
±1 candle. De laatste 5 afwisselende extremen E1..E5 worden getoetst. Tolerantie 'gelijk' = 15% van de
vensterrange (LMW 1,5% gold voor dagkoersen van aandelen; hier geschaald naar de range).
- HS: E1 top, E3 > E1, E3 > E5, E1≈E5, E2≈E4 → SELL.   IHS: spiegelbeeld → BUY.
- BTOP: E1 top, E1 < E3 < E5, E2 > E4 → SELL.          BBOT: spiegelbeeld → BUY.
- TTOP: E1 top, E1 > E3 > E5, E2 < E4 → SELL.          TBOT: spiegelbeeld → BUY.
- RTOP: E1 top, toppen binnen ½ tolerantie van hun gemiddelde, bodems ook, laagste top > hoogste bodem → SELL.
- RBOT: spiegelbeeld → BUY.
Elke vorm (zelfde E1..E5) telt één keer: bij de eerste candle waarop hij herkend wordt.

## H21B — analoge voorspelling / naaste buren (H1, H4 = 2 hypothesen)
Kenmerk: de laatste 24 rendementen (slot/slot), gedeeld door de ATR14 van dat moment. Per kalenderjaar Y: zoek
voor elke candle van Y (elke 8e, geen overlap) de 50 meest gelijkende momenten in ALLE data vóór jaar Y (Euclidisch).
Voorspelling = teken van het gemiddelde 8-candle-vervolg van die 50. Alleen handelen als ≥ 60% van de buren
dezelfde kant op ging. Eerste jaar met handel: 2005 (minimaal 2 jaar geschiedenis).

## H21C — 'beeldlezer' licht (H1, H4 = 2 hypothesen)
Torch is niet beschikbaar en installeren kan niet; daarom GEEN echt CNN maar een klein neuraal net (sklearn
MLPClassifier, 1 laag van 32, seed 7) op een 'plaatje' van de laatste 20 candles: open/hoog/laag/slot van elke
candle als positie (0–1) binnen de 20-candle-range = 80 getallen. Doel: vervolg over 8 candles omhoog ja/nee.
Alleen getraind op ontwikkeling (elke 8e candle); bevroren toegepast op validatie en test. Handelen als
kans > 0,55 (BUY) of < 0,45 (SELL). Ontwikkeling is hier in-sample en telt dus NIET als bewijs: voor H21C geldt
val t ≥ 1,65 én test t ≥ 1,65 én de gepoolde val+test t ≥ de vereiste t van de teller.

## Criterium (20 hypothesen, teller +20)
H21A/B: route A (vereiste t van de teller) of route B (ontw t ≥ 2,58, val t ≥ 1,65, test t ≥ 1,65). H21C: zie boven.
Altijd ook: dezelfde regel op zilver (bruto) gemiddeld > 0. Niets gaat naar de bot zonder akkoord van de eigenaar;
een winnaar gaat eerst naar de VOLGLIJST en de kluis 2025–26.
