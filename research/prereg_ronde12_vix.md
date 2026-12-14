# Vooraf vastgelegd — ronde 12A: angstpieken (VIX) en goud (14-12-2026, vóór enige test)

Waarom: goud reageert op paniek in aandelen (veilige haven), maar wordt in een liquiditeitscrisis eerst mee verkocht
(2008, maart 2020) en herstelt daarna. Andere informatiebron dan de goudkoers zelf (VIX, CBOE, dagslot).

Trigger (alleen info die bekend is bij het VIX-slot 16:15 NY): VIX-slot ≥ 20% boven het slot van de vorige dag.
Instap: goud LONG bij de heropening 18:00 NY dezelfde dag (eerste M1 vanaf 18:00 NY). Uitstap: 16:50 NY op de
5e handelsdag daarna. Geen stop (onderzoek); resultaat in R = winst / ATR20 (dag), na kosten (0,32/3650 × prijs)
en swap long (−0,766/3650 per nacht, rollover di–za, woensdag 3×).
- V1 veilige haven: elke trigger.
- V2 liquidatie-herstel: alleen als goud op de triggerdag daalde (slot 16:50 NY < slot 16:50 NY dag ervoor).
- Vergelijking (geen hypothese): dezelfde instap/uitstap op ALLE handelsdagen (altijd-long) — een strategie moet
  in validatie én test beter zijn dan deze basis, anders is het alleen de goudstijging.
Toets: ontwikkeling 2003–14, validatie 2015–19, test 2020–24, 2025–26 info. Geslaagd = gem R > 0 met t ≥ vereiste t
(Bonferroni) in ontwikkeling, gem R > 0 in validatie en test, én boven altijd-long in validatie en test.
Telt als 2 hypothesen. Zilver (XAGUSD Forex Tester) als controle.
