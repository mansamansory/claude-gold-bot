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
