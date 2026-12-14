# Vooraf vastgelegd — ronde 12B: instapmomenten (14-12-2026, vóór enige test)

Opdracht eigenaar 14-12 13:12: "analyseer instapmomenten en voer gelijk backtests uit".
Data: Forex Tester M1 XAUUSD 2003–2026 (controle: XAGUSD). Kosten 0,32/3650 × prijs per trade (spread+commissie),
geen swap (alles binnen de dag). R = resultaat / ATR20 (dag, vorige dag). Splitsing: ontwikkeling 2003–14,
validatie 2015–19, test 2020–24, 2025–26 alleen info. Geslaagd = gem R > 0 met t ≥ vereiste t (Bonferroni,
research/teller.py) in ontwikkeling, én gem R > 0 in validatie en test. Telt als 3 hypothesen.

H1 London PM-fix: elke handelsdag SHORT van 14:45 tot 15:15 Londense tijd (koers bij de eerste M1 vanaf die tijden).
   Achtergrond: koersdruk rond de middagvaststelling (Abrantes-Metz & Metz 2014; Caminschi & Heaney 2014).
H2 London AM-fix: elke handelsdag SHORT van 10:15 tot 10:45 Londense tijd.
H3 Uur-van-de-week: per uur (ma–vr × 24 uur, New Yorkse tijd) het gemiddelde rendement van dat uur na kosten in
   ALLEEN de ontwikkelperiode. De 5 uren met de hoogste t-waarde → LONG dat uur; de 5 met de laagste → SHORT.
   Die keuze wordt bevroren en daarna alleen in validatie/test gehandeld (1 uur vasthouden). De ontwikkel-t van H3
   is per constructie opgeblazen; voor H3 telt alleen: gem R > 0 in validatie én test, en t ≥ 2 op validatie+test samen.
Uitkomst ook beschrijvend: kaart van gemiddeld rendement per uur van de week (geen hypothese).
