# Pre-registratie ronde 40 — WEEKTREND_V1 (23-12-2026, vastgelegd vóór de eerste run)

Opdracht eigenaar 23-12-2026: aparte tactiek voor trades van ongeveer een week, mee met de trend, instappen verdeeld
over de week, grotere doelen; uitzoeken wat lange-termijn-KOPEN oplevert, niet alleen shorts.

## Regels (servertijd = New York + 7 u; alleen afgesloten candles)
- Trend OP: laatste dagslot > EMA50(D1) én EMA20 > EMA50 (D1) én laatste weekslot > EMA20(W1). Trend NEER: spiegelbeeld.
- Instap op de open na een gesloten H4-candle, max 1 per dag, max 4 per week, max 4 tegelijk open, geen instap op vrijdag:
  - TERUGVAL: H4-low raakt EMA20(H4), slot er weer boven, stijgende candle (short: spiegelbeeld).
  - VERDEELD: elke ma t/m do om 08:00 server, zolang de trend klopt (geen verdere timing).
  - UITBRAAK: H4-slot boven de hoogste koers van vorige week (short: onder de laagste).
- Stop 1,0 × ATR14(D1) = 1R. Gekozen zodat 0,01 lot op een rekening van $10k ongeveer past.
- Uitstap WEEK: doel 3R, uiterlijk na 5 handelsdagen.
- Uitstap TREND: doel 5R; na +1,5R loopt de stop 1,5R onder de top mee; dicht bij omslag van EMA20/50 (D1); max 20 handelsdagen.
- 3 instappen × 2 uitstappen × koop/verkoop apart = 12 hypothesen.

## Kosten
0,32/3650 × prijs per trade; swap koop −0,766/3650, verkoop +0,251/3650 per nacht, woensdag 3×. Ook getoond: zonder swap.
Raakt een uurcandle stop én doel, dan telt de stop. Bij een gat telt de openingskoers (stop) of het doel zelf.

## Beoordeling (R per trade; t op weeksommen, want trades in dezelfde week overlappen)
Ontwikkeling 2003–14, validatie 2015–19, test 2020–nov 2024. Kluis dec 2024–okt 2026 apart getoond, ter info.
GESLAAGD alleen als alles klopt: PF ≥ 1,30 t/m 2020 én vanaf 2021 (regel eigenaar, incl. kluis); route A (t ≥ Bonferroni)
of route B (t ≥ 2,58 / 1,65 / 1,65); beter dan 95% van willekeurige instappen (zelfde jaar, kant, stop en uitstap); zilver positief.
Alleen PF gehaald = KANDIDAAT voor demo (besluit eigenaar). Anders AFGEVALLEN. Na de run niets bijstellen.
Wed Dec 23 10:11:18 UTC 2026
