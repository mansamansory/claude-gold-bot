# Ronde 43 + tactiekfabriek generatie 3 — uitslag 23-12-2026 (BACKTEST goud 6-5-2003 t/m 30-10-2026)

Regels vooraf vastgelegd in prereg_ronde43.md (commit 0a20990). Teller 485 → 488, vereiste t 3,89. Eén run.
Rekenfout hersteld zonder iets aan de regels te veranderen: de eerste aanroep stopte vóór enige uitkomst op een
JSON-typefout (numpy-bool); gecorrigeerd en dezelfde run opnieuw gestart.

## Ronde 43 — 0 van 3 geslaagd
| Hypothese | n ontw/val/test | t ontw / val / test | PF t/m 2020 | PF 2021–nov 2024 | zilver 2011–24 | Oordeel |
|---|---|---|---|---|---|---|
| H43A Azië koopt westerse daling (19→03 NY na NY-daling ≥ 0,75 ATR) | 175/51/64 | 0,84 / −1,31 / 0,12 | 1,06 | 1,16 | −0,145% t −2,0 | AFGEVALLEN |
| H43B Weekomkeer (|z| ≥ 1,5, ma 02 → vr 16 NY) | 64/28/32 | −0,02 / −0,92 / 0,81 | 1,00 | 1,18 | +0,031% | AFGEVALLEN (ook te weinig n) |
| H43C Slotlocatie-doorloop (slot in 10% uiterste, range ≥ ATR) | 229/91/116 | 0,47 / −0,76 / 1,29 | 1,07 | 1,22 | +0,128% t 1,0 | AFGEVALLEN |
Data-gaten (trade overgeslagen): H43A 176 opzoekingen goud / 109 zilver, H43B 92/45, H43C 20/17.
Info (telt niet): onvoorwaardelijk long 19→03 NY ma–do: t 2,71 / 1,05 / 1,57, PF 1,18 / 1,10 / 1,15 — zelfde beeld als
G2 (Azië-long, afgevallen): klein, onder de kostendrempel van PF 1,30.

## Tactiekfabriek generatie 3 (seed 1514): 0 kandidaten
12.777 regels op 2003–14, 759 door beide helften (t ≥ 2,58), top 10 getoetst; drempel samen t ≥ 3,14 (30 fabrieksregels).
Beste samen: H1 LONG vr + sterke uurcandle + bovenlont, 16 u: val t 1,72, test t 0,92, samen t 1,86. Acht van de tien
regels bevatten 'vrijdag long' (bekend vrijdag-/weekendeffect, R4/G1) — geen nieuw mechanisme. Nr. 1 (M15 short NY 17–19)
zit tegen de dagpauze aan en viel weg op ongeziene data (t −0,23 / 0,04). Details: research/fabriek/generatie_20261223_204659_s1514_uitslag.json.
