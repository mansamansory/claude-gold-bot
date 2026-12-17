# Pre-registratie ronde 28 — scalpen op de dollar: "als de dollar verkoopt, koopt goud" (17-12-2026 23:25 NL, vóór de toets)

Opdracht eigenaar 17-12 23:19: "Wanneer USD verkoopt gaat goud kopen. Hou 2 verschillende valuta naast elkaar en kijk of
dit werkt; zo ja op papier op actuele data testen, en als dat werkt als strategie op de demo."
Verschil met ronde 20 (H20A, 5-min-impuls, 15 min vasthouden: niet geslaagd): hier korte scalp (1 min signaal, 5 min
vasthouden) en een trendvariant (dollar-trend + terugval goud). Dollar = EURUSD omgekeerd (EURUSD omhoog = dollar zwak).
Data: goud XAUUSD M1 (Forex Tester), EURUSD M1 (HistData, NY-tijd gecorrigeerd), zilver M1 schoon (vanaf 2011) als
controle. Alleen minuten die in beide reeksen bestaan. Splits: ontwikkeling 2003–2014, validatie 2015–2019, test 2020–2024.
Alleen signalen 07:00–20:00 UTC. Kosten goud 0,32/3650 × prijs per trade (protocol); zilver bruto.

## H28A — 1-minuut-scalp
σ = standaardafwijking van de 1-min-logrendementen van de afgelopen 1.440 minuten (zonder de huidige minuut).
EURUSD-minuut > +2σ_eur terwijl de goudminuut < +0,5σ_goud (goud is nog niet mee) → KOOP goud op de open van de volgende
minuut, sluit op de close 5 minuten later. Spiegel (dollar sterk): EURUSD < −2σ_eur en goud > −0,5σ_goud → VERKOOP.
Geen overlap: volgende instap pas na het sluiten.

## H28B — dollar-trend + terugval goud
EURUSD 30-min-verandering > +1,5 × σ_eur × √30 én goud 5-min-verandering < 0 → KOOP goud op de volgende open; stop 0,25 %,
doel 0,375 % (1,5×), uiterlijk na 60 min dicht. Spiegel voor verkopen. Geen overlap.

## Slagen (beide eisen)
1. Goud na kosten: route A (vereiste t uit de teller) of route B (ontw t ≥ 2,58, val ≥ 1,65, test ≥ 1,65), gem > 0;
2. werkwijze eigenaar 17-12: profit factor na kosten ≥ 1,30 t/m 2020 ÉN 2021–2024; zilver bruto gem > 0.
Geslaagd → papieren test op actuele data (oefenarena, 30 vooruit-trades), daarna pas demo met akkoord eigenaar.
