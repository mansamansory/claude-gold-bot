# Ronde 40 — WEEKTREND_V1, uitslag 23-12-2026 (BACKTEST, geen demo of live)

Oordeel: 0 van 12 geslaagd. Regels vooraf vastgelegd in prereg_ronde40_weektrend.md; na de run niets bijgesteld.
Teller 464 -> 476, vereiste t 3,88. Data: Forex Tester goud M1 6-5-2003 t/m 30-10-2026, gerekend op uurcandles.

| Variant | n | PF t/m 2020 | PF vanaf 2021 | t ontw / val / test | PF zilver | beter dan willekeurig | totaal R | diepste daling R |
|---|---|---|---|---|---|---|---|---|
| KOOP_TERUGVAL_WEEK | 1077 | 1.22 | 1.85 | 2.03 / -0.35 / 2.04 | 1.12 | 83.5% | 177.9 | 33.1 |
| KOOP_TERUGVAL_TREND | 902 | 1.28 | 1.95 | 2.28 / -1.45 / 2.24 | 1.18 | 77.0% | 208.9 | 58.0 |
| KOOP_VERDEELD_WEEK | 2513 | 1.08 | 1.49 | 0.83 / -0.35 / 2.07 | 1.06 | 7.0% | 227.4 | 104.2 |
| KOOP_VERDEELD_TREND | 1556 | 1.15 | 1.83 | 0.9 / -0.1 / 2.44 | 1.13 | 19.0% | 268.3 | 105.5 |
| KOOP_UITBRAAK_WEEK | 1084 | 1.09 | 1.74 | 0.78 / -0.59 / 1.57 | 1.21 | 40.5% | 134.4 | 50.7 |
| KOOP_UITBRAAK_TREND | 860 | 1.26 | 2.14 | 1.17 / -0.2 / 2.09 | 1.37 | 67.0% | 215.6 | 50.8 |
| VERKOOP_TERUGVAL_WEEK | 569 | 1.07 | 0.91 | 0.07 / 0.61 / -0.47 | 0.92 | 13.0% | 7.5 | 42.9 |
| VERKOOP_TERUGVAL_TREND | 475 | 1.16 | 0.8 | 0.43 / 0.63 / -0.96 | 0.91 | 7.5% | 20.4 | 56.1 |
| VERKOOP_VERDEELD_WEEK | 1306 | 0.99 | 0.96 | 0.28 / -0.38 / -0.69 | 0.9 | 2.0% | -10.5 | 83.2 |
| VERKOOP_VERDEELD_TREND | 833 | 1.0 | 0.89 | 0.02 / 0.16 / -1.07 | 0.83 | 0.0% | -12.9 | 104.9 |
| VERKOOP_UITBRAAK_WEEK | 415 | 0.93 | 0.74 | 0.06 / -0.99 / -0.22 | 0.9 | 1.5% | -28.2 | 38.9 |
| VERKOOP_UITBRAAK_TREND | 362 | 1.1 | 0.8 | 0.4 / 0.18 / -1.04 | 0.75 | 8.5% | 4.3 | 41.6 |

- KOOP + TREND komt het dichtst bij: TERUGVAL (PF 1,28 / 1,95) en UITBRAAK (1,26 / 2,14). Beide missen de 1,30 t/m 2020.
- 2015-2019 is voor alle zes koopvarianten verliesgevend. Diepste daling UITBRAAK: aug 2011 tot dec 2018.
- Geen koopvariant is duidelijk beter dan willekeurig kopen in dezelfde jaren (eis 95%): de winst komt vooral uit de stijging van goud zelf.
- VERKOOP: geen enkele variant heeft een voorsprong, ook niet in dalende trend.
- Swap is als vast percentage van nu gerekend; voor jaren met lage rente is dat waarschijnlijk te streng voor koop en te gunstig voor verkoop.
- Controles: op een toevalsmarkt is het resultaat ongeveer 0; afgekapte data geeft dezelfde signalen (geen vooruitkijken);
  de module strategy/weektrend.py geeft dezelfde signalen (steekproef 400) en dezelfde uitstap (860 van 860 trades).
- De module is gebouwd op UITBRAAK + TREND + KOOP. Die keuze is ná de uitslag gemaakt, dus alleen nieuwe metingen tellen als bewijs.
