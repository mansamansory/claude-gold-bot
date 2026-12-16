# Pre-registratie ronde 27 — patronen uit EURUSD die op meerdere markten werken (16-12-2026 22:35 NL, vóór de toets)

Opdracht eigenaar 16-12 19:54: "Zoek in de gemeten data van USD/EUR ook tactieken en patronen die eventueel voor
meerdere koersen bruikbaar zijn. Kijk naar instapmomenten, herkenning van omslag van de markt, met gepaste regels."
Data: EURUSD M1 HistData 2003–2024 (NY-tijd gecorrigeerd), XAUUSD/XAGUSD M1 Forex Tester. Bewerkt op M5-candles.
Splits: ontwikkeling 2003–2014, validatie 2015–2019, test 2020–2024. Dag = handelsdag New York (17:00 NY-grens).

## Drie hypothesen (vast, niets bijstellen na de uitslag)
- H27A Liquiditeits-sweep van het dagextreem (omslag): tussen 07:00 en 20:00 UTC de eerste M5-candle waarvan de
  high boven het hoog van de vorige handelsdag komt maar de close eronder → SELL op de open van de volgende candle;
  stop = high van die sweep-candle; doel 1,5× risico; uiterlijk na 4 uur dicht. Spiegel voor het laag (BUY). Per dag
  hooguit één trade per kant. Risico < 0,02 % van de prijs → overslaan (te klein voor kosten).
- H27B Doorbraak van de Aziatische range (instapmoment): range 00:00–07:00 UTC. Eerste M5-close boven het hoog of
  onder het laag tussen 07:00 en 10:00 UTC → instap in die richting op de volgende open; stop = midden van de range;
  doel 1× rangebreedte vanaf de instap; om 16:00 UTC dicht. Eén trade per dag.
- H27C Uitputting en omslag (H1): RSI(14) op H1 < 20, daarna de eerste H1-candle die hoger sluit dan hij opende →
  BUY op de volgende open; stop = laagste low van de laatste 3 H1-candles; uiterlijk na 6 uur dicht. Spiegel RSI > 80.

## Kosten (per trade, op de prijs)
EURUSD 0,8 pip incl. commissie = 0,00008 absoluut; goud 0,32/3650 × prijs; zilver alleen bruto (controle).
Swap verwaarloosd (≤ 6 u, intraday).

## Slagen (alle drie nodig)
1. EURUSD route A (vereiste t uit de teller) óf route B (ontw t ≥ 2,58, val ≥ 1,65, test ≥ 1,65), na kosten;
2. goud, hele periode 2003–2024 na kosten: gem > 0 en t ≥ 1,65 ("ook op een andere markt");
3. zilver bruto gem > 0.
Geslaagd → voorstel aan eigenaar (nooit automatisch activeren). Niet geslaagd → alleen in de catalogus.

## Uitslag (16-12-2026 22:45) — ALLE DRIE NIET GESLAAGD (vereiste t 3,72)
| | EURUSD ontw / val / test (gem %, t) na kosten | goud 2003–24 na kosten |
|---|---|---|
| H27A sweep dagextreem | −0,004 (−1,7) / −0,013 (−3,2) / −0,012 (−3,6) | −0,010 %, t −3,2 |
| H27B Azië-doorbraak | −0,005 (−1,0) / −0,012 (−2,0) / −0,003 (−0,5) | −0,012 %, t −1,7 |
| H27C uitputting H1 | −0,016 (−1,2) / −0,003 (−0,1) / −0,007 (−0,4) | −0,002 %, t −0,1 |
Conclusie: geen van de drie geeft na kosten een voorsprong, op EURUSD noch op goud. Zilver (bruto) ook negatief, met
de kanttekening dat het zilverbestand zonder de gebruikelijke schoonmaak is gebruikt (veranderde het oordeel niet).
