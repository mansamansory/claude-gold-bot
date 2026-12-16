# Ronde 24 — historische toets vóór elke AI-instap (situatiefilter) (VOORAF vastgelegd 16-12-2026, vóór de eerste run)
Opdracht eigenaar 16-12 15:17/15:18: 'kan de AI koop- of verkoopscore gelijk gebacktest worden voordat het besluit
genomen wordt … betrouwbaarder dan blind de AI vertrouwen' → 'ja bouw die backtest voor de AI-besluiten'.
Script: research/ronde24_situatiefilter.py. Data goud + zilver M1 (Forex Tester) tot 2024-12-01.

## Situatie
Elke 15 minuten (M15-open), alleen gesloten informatie, kansenlijst exact zoals de bot (zie ronde 23). Elke kans krijgt
een categorie (strategy/situatiefilter.kans_type): sweep_m15, sweep_h1, breuk_m15, breuk_h1, verzwakking_m15,
verzwakking_h1, structuur_h1, niveau_vandaag, niveau_vorige_dag, beweging_mee, beweging_overstrekt.
Situatie voor een richting = (richting, gesorteerde set categorieën in die richting); geen kans = 'geen'.

## Uitkomst per moment en richting
Hypothetische trade op de M15-open: stop 0,5% ('middel', het meest gekozen AI-voorstel), doel 2×, uit op stop/doel
(M15 high/low, eerst de stop), maximaal 5 handelsdagen (dan op de slot). Kosten 0,32/3650 × prijs. R = resultaat/stop.

## Tabel en filters (geschat op 2003–2019, NOOIT op 2020–2024)
Per situatie: n, gemiddelde R, t (op niet-overlappende trades: binnen een situatie pas een nieuwe meting als de vorige
gesloten is).
- F1 'toelaten alleen bij bewijs': instap in die richting mag alleen als n ≥ 200 én gem > 0 én t ≥ 1,0.
- F2 'veto bij duidelijk verlies': instap wordt tegengehouden als n ≥ 200 én t ≤ −2,0; anders toegestaan.

## Toets (2020–2024, ongezien) — teller +2
Per filter: alle M15-momenten waarop het filter een richting toestaat (bij beide toegestaan: de richting met het hoogste
historische gemiddelde), steeds één trade tegelijk (geen overlap). Slaagt als: gem R > 0 én t ≥ 2,0 op 2020–2024, én
beter dan zonder filter (zelfde opzet, richting met de meeste kansen), én zilver 2020–2024 (bruto, tabel van goud) > 0.
Activeren in de bot (regel R8, alleen als extra controle ná de AI): F1 als F1 slaagt; anders F2 als F2 slaagt; slaagt
geen van beide, dan wordt de tabel alleen getoond (informatief, 'historisch: n, gem R') en NIET als filter gebruikt.
