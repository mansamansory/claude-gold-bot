# Pre-registratie ronde 39 — kantoor 2: externe EA 'Goud_GroteBar_2028661' (21-12-2026 09:35 NL, vóór de run)

Bron: zip van eigenaar (21-12 09:16), gemaakt met StrategyQuant X. Scan: geen DLL/WebRequest/sockets; alleen
GlobalVariables + logbestanden in de MT5-zandbak. .ex5 is versleuteld (niet te controleren) → alleen de .mq5 is leidend.
Vereist de StrategyQuant-indicatoren SqATR en SqLowest in MQL5\Indicators, anders start hij niet (init faalt).

## Regels volgens de BRONCODE (variant S)
Goud H4 (servertijd = New York + 7 u, zoals FTMO/Pepperstone). Bij opening van een nieuwe H4-candle, kijkend naar de
laatst gesloten candle (1): KOOP als slot1 − open1 > 1,75 × ATR20(1) en StdDev14(typisch, candle 2) > 0,2201 (bij goud
praktisch altijd waar) en geen positie. Stop = instap − 2,3 × ATR14(1), doel = instap + 1,6 × ATR14(1).
Vervroegd uit bij opening als slot1 < laagste low van 30 candles (t/m candle 2), en na 12 candles. Max 1 trade/dag.
## Variant L volgens de LEESMIJ: stop 2,2 × ATR, doel 1,5 × ATR, laagste 30, GEEN 12-candle-limiet.
ATR = gemiddelde true range (SMA). Kosten: 0,32/3650 relatief + swap long −0,766/3650 per nacht (woensdag 3×).
## Toetsing (2 varianten in de teller)
Ontwikkeling 2003–14, validatie 2015–19, test 2020–24; kluis 2025-01 t/m 2026-10 (alleen info). Per periode n, gem %,
gem R, PF, t. Regel eigenaar: PF ≥ 1,30 t/m 2020 én vanaf 2021. Vergelijking: willekeurige koop op dezelfde dagen
van de week met dezelfde stop/doel/uitstap ('elke koper verdiende' — de LEESMIJ waarschuwt hier zelf voor).

## Uitslag (21-12-2026 09:55) — beste externe kandidaat tot nu toe; ONBEWEZEN (route B faalt op test)
Variant S (broncode), na kosten+swap: 2003–14 n 195, +0,23%/trade, t 2,86, PF 1,61 · 2015–19 n 90, t 1,79, PF 1,51 ·
2020–24 n 93, t 0,30, PF 1,07 · kluis 2025–26 n 20, PF 3,0. Alles n 398, +0,19%, t 3,64, PF 1,51.
PF t/m 2020 1,57, vanaf 2021 1,36 → haalt de PF-1,30-regel van de eigenaar. Willekeurig kopen met dezelfde uitstap:
−0,016% ± 0,06 → de grote-bar-instap voegt echt iets toe boven 'elke koper verdiende'.
Variant L (leesmij): vergelijkbaar (t 3,42, PF 1,47; validatie zwakker t 0,96).
Route A (t 3,87) en route B (test t ≥ 1,65) niet gehaald: 2021–23 drie verliesjaren (−3,9 / −0,7 / −2,4 R), zelfde als de
maker meldt. 2003–2017 lag waarschijnlijk buiten de data van de maker (FTMO-tester vanaf 2018) en is daar positief.
Oordeel: KANDIDAAT voor demo in kantoor 2 (eigenaar wil dat); niet voor echt geld.
