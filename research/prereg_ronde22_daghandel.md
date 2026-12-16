# Ronde 22 — DAGHANDEL: één trendpositie per handelsdag (VOORAF vastgelegd 16-12-2026, vóór de eerste run)
Opdracht eigenaar 16-12 14:44: daytrading-tactiek, positie van opening tot sluiting van de markt, instap op basis van
de trend, max €25 verlies per dag, blokkade bij −€50 opgeteld, stop loopt mee vanaf +€25 winst, daaronder vast.
Keuze eigenaar (14:5x): 0,01 lot ('minste kosten, meeste betrouwbaarheid') → €25 ≈ stop van ±0,7% van de prijs.
Script: research/ronde22_daghandel.py. Data goud + zilver M1 (Forex Tester) tot 2024-12-01.
Splitsing: ontwikkeling 2003–2014, validatie 2015–2019, test 2020–2024 (kluis 2025–26 dicht).

## Handelsdag
Goud handelt van ±18:00 NY tot ±17:00 NY de volgende dag (dagelijkse pauze ±17:00–18:00 NY). Een handelsdag = de dag
waarop hij SLUIT (ma t/m vr). Uitstap uiterlijk 16:50 NY (vóór de pauze, geen swap). Max één positie per handelsdag.

## Trend (alleen gesloten informatie)
D1-candles in NY-tijd (17:00→17:00). Trend OP als slot D1 > EMA20(D1) én EMA20 > EMA50; NEER spiegelbeeld; anders geen
trend → geen trade. Gebruikt wordt de laatste GESLOTEN D1-candle vóór de instap.

## Uitvoering (gelijk voor alle varianten)
Stop = 0,7% van de instapprijs (≈ €25 bij 0,01 lot op het huidige niveau). Geen vast doel.
Meelopende stop (regel eigenaar): zolang de winst < 1 × stop (= +€25) blijft de stop op de originele plek; vanaf
+1 × stop volgt de stop op 1 × stopafstand achter de beste koers (eerst dus break-even), en gaat nooit terug.
Uit op stop/meeloopstop (M1 high/low; bij twijfel binnen één minuut eerst de stop) of om 16:50 NY op de open.
Kosten 0,32/3650 × prijs per trade, geen swap (binnen de dag).

## Hypothesen (5; teller +5) — instapmoment, richting = D1-trend
- H22A open: 18:05 NY (eerste minuten na de heropening).
- H22B Londen: 03:00 NY.
- H22C New York: 09:30 NY.
- H22D Londen + Azië-bevestiging: 03:00 NY, alleen als de beweging 18:00→03:00 NY dezelfde kant op ging als de trend.
- H22E New York + nacht-bevestiging: 09:30 NY, alleen als de beweging 18:00→09:30 NY dezelfde kant op ging als de trend.

## Criterium
Route A (vereiste t van de teller) of route B (ontw t ≥ 2,58, val t ≥ 1,65, test t ≥ 1,65), én zilver (bruto) gem > 0.
Keuze voor de bot (eigenaar wil hem hoe dan ook laten draaien, op demo én in de oefenarena): de variant met de hoogste
t op ONTWIKKELING alleen. Zijn validatie/test-uitslag wordt eerlijk gemeld; zonder slagen blijft hij ONBEWEZEN.
Alle 5 varianten oefenen daarnaast in de oefenarena (familie DAG).
