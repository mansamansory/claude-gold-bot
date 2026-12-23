# Pre-registratie ronde 43 (23-12-2026, vastgelegd vóór de eerste run)

Drie nieuwe hypothesen, elk met een economisch mechanisme, niet eerder in de catalogus. Eén run, niets bijstellen.
Script: research/ronde43.py. Teller 485 → 488, vereiste t (route A) 3,88.

Tijden in New York-tijd (zomertijd automatisch via zoneinfo; data = UTC). Prijs op een tijdstip = open van de eerste
M1-candle op of na dat tijdstip, alleen als die binnen 10 minuten ligt (anders trade overslaan: data-gat).
Handelsdag = 17:00–17:00 NY (dagpauze 17:00–18:00 nooit gebruikt). ATR14 = gemiddelde ware range van de 14
voorgaande handelsdagen (alleen bekende dagen).
Kosten 0,32/3650 × prijs per trade; swap per rollover (17:00 NY) long −0,766/3650, short +0,251/3650 × prijs,
woensdag 3×.

## H43A — 'Azië koopt de westerse daling' (prijsgevoelige fysieke vraag in Azië na papieren verkoop in NY)
Ma–do: als goud van 08:00 tot 16:55 NY ≥ 0,75 × ATR14 daalt → long van 19:00 NY tot 03:00 NY de volgende ochtend.
Geen rollover → geen swap. Info (telt niet): dezelfde uren onvoorwaardelijk long.

## H43B — weekomkeer (liquiditeitsvoorziening, Lehmann 1990 / Jegadeesh 1990)
Weekrendement vr 16:55 → vr 16:55 NY, z = rendement / standaardafwijking van de 52 voorgaande weken.
z ≤ −1,5 → long, z ≥ +1,5 → short, van maandag 02:00 NY tot vrijdag 16:00 NY (4 rollovers, woensdag 3× = 6 swapdagen).

## H43C — slotlocatie-doorloop (opgeknipte institutionele orders, Kyle 1985 / order splitting)
Handelsdag (ma–do afgesloten om 17:00 NY) met range ≥ 1,0 × ATR14 en slot in de bovenste 10% van de range → long,
onderste 10% → short, van 19:00 NY tot 16:00 NY de volgende dag. Geen rollover → geen swap.

## Criterium (alle drie gelijk)
Ontwikkeling 2003–14, validatie 2015–19, test 2020–nov 2024 (op instapdatum).
Slaagt als ALLE gelden: (1) PF na kosten ≥ 1,30 t/m 2020 én vanaf 2021 (t/m nov-2024; de kluis telt niet);
(2) route A (ontwikkeling t ≥ 3,88) óf route B (ontw t ≥ 2,58, val t ≥ 1,65, test t ≥ 1,65);
(3) zilver (opgeschoond, vanaf 2011, zelfde regel) gemiddeld netto > 0. Minimaal 30 trades per tijdvak voor een oordeel.
Kluis dec-2024 → okt-2026 alleen getoond als een hypothese 1–3 haalt.
Artefactcontrole: aantal overgeslagen trades door data-gaten wordt gerapporteerd.
Geslaagd = KANDIDAAT (alleen observatie, geen orders).
