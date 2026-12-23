# Ronde 41 en 42 — uitslag 23-12-2026 (BACKTEST goud 6-5-2003 t/m 30-10-2026)

Regels vooraf vastgelegd in prereg_ronde41_42.md. Teller 476 -> 485, vereiste t 3.88. Niets bijgesteld na de run.

## Ronde 41 — downtrend eerder herkennen: 0 van 3 geslaagd
| Variant | n | PF t/m 2020 | PF vanaf 2021 | t ontw / val / test | PF zilver |
|---|---|---|---|---|---|
| BASIS_R40 | 362 | 1.1 | 0.8 | 0.4 / 0.18 / -1.04 | 0.75 |
| SNEL | 576 | 0.91 | 0.59 | -0.44 / 0.07 / -2.2 | 0.95 |
| STRUCTUUR | 447 | 0.87 | 0.47 | -0.55 / -0.04 / -4.15 | 0.73 |
| VANAF_TOP | 614 | 0.95 | 0.64 | -0.27 / 0.36 / -1.91 | 0.94 |

Mediane daling voordat NEER begint: basis -10,2%, SNEL -7,1%, STRUCTUUR -8,9%, VANAF TOP -6,8%. Eerder, maar vaker vals:
44%, 40% en 46% van de NEER-dagen viel in een echte daling (basis 50%). Alle drie verliezen meer dan de basis.

## Ronde 42 — kantoor 2 GroteBar: basis blijft KANDIDAAT, 0 van 6 nieuwe varianten geslaagd
| Variant | n | PF t/m 2020 | PF vanaf 2021 | t ontw / val / test | PF zilver |
|---|---|---|---|---|---|
| BASIS (draaiende EA) | 398 | 1.61 | 1.4 | 3.04 / 1.96 / 0.39 | 1.04 |
| VERKOOP | 415 | 1.04 | 0.92 | 0.49 / 0.59 / -0.77 | 1.13 |
| VERKOOP_NEER | 106 | 1.46 | 0.93 | 2.13 / -0.58 / -0.04 | 0.9 |
| KOOP_OP | 202 | 1.33 | 1.81 | 1.15 / 0.71 / 1.69 | 0.98 |
| KOOP_NIET_NEER | 279 | 1.46 | 1.62 | 2.15 / 0.78 / 1.41 | 1.07 |
| KOOP_H1 | 1647 | 1.02 | 0.86 | 0.11 / 0.13 / -0.72 | 1.0 |
| KOOP_D1 | 40 | 1.86 | 5.04 | 0.7 / None / 10.78 | 0.9 |

KOOP_D1 heeft maar 40 trades: te weinig voor een oordeel. Lege PF = te weinig trades of geen verliezers.

### Stress op de basis
| Variant | n | PF t/m 2020 | PF vanaf 2021 | PF test 2020-24 | t alles |
|---|---|---|---|---|---|
| kosten x2 | 398 | 1.58 | 1.37 | 1.07 | 3.72 |
| kosten x3 | 398 | 1.55 | 1.34 | 1.05 | 3.55 |
| kosten x5 | 398 | 1.49 | 1.29 | 1.0 | 3.21 |
| zonder swap | 398 | 1.74 | 1.49 | 1.18 | 4.57 |
| 1 candle later | 388 | 1.38 | 1.26 | 1.02 | 2.52 |
| schuif 1u | 426 | 1.27 | 1.42 | 1.19 | 2.31 |
| schuif 2u | 463 | 1.21 | 0.78 | 0.8 | 0.76 |
| schuif 3u | 482 | 1.23 | 1.01 | 1.0 | 1.47 |
| doel 1x (alleen tijd/stop/low) | 359 | 1.81 | 1.22 | 0.96 | 3.67 |

- Controle: ronde 39 exact teruggerekend (n 398, PF 1,51). Basis hier 1,56 door correcte swaptelling (7 nachten per week).
- 400 instellingen: 100% winstgevend over alles, 58% haalt PF 1,30 in beide delen. Alleen beschrijvend.
- Verschoven H4-candles (2 of 3 uur) halen het voordeel grotendeels weg, en zilver bevestigt niet: zwakke punten.
- Diepste daling 8,9R (sep 2020 - feb 2024). Ongeveer 17 trades en +2R per jaar.
- Marktfases: grote dalingen PF 1,30 (n 81), daarbuiten 1,65 (n 317).
- Kosten zijn die van Pepperstone; FTMO-spread en -swap zijn niet gemeten.
