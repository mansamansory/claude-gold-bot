# Onderzoeksprotocol — wekelijkse ronde (vastgelegd 06-12-2026, akkoord eigenaar)

Doel: blijvend zoeken naar tactieken met een echte voorsprong, zonder toevallige 'winnaars' te kweken.

1. **Ritme**: elke zondagavond één ronde, max. 5 hypothesen. Bronnen: tradedagboek eigenaar (/trade), video's/scripts
   die de eigenaar stuurt, forums (ForexFactory, TradingView, MQL5-blogs, Reddit), literatuur, varianten op wat
   standhoudt (tijd-ankers).
2. **Voorregistratie**: regels + criterium in een script, gecommit vóór de eerste run. Na de run niets meer bijstellen;
   alleen aantoonbare rekenfouten herstellen en melden.
3. **Teller**: elke getoetste hypothese telt in `research/hypothesen_teller.json`. Vereiste t in de ontwikkelingsperiode
   = max(2,58; Bonferroni over het TOTAAL aantal ooit getoetste hypothesen, tweezijdig 5%).
4. **Data**: Forex Tester M1 2003-05 t/m 2024-11 (ontwikkeling 2003-14, validatie 2015-19, test 2020-24) + zilver
   (opgeschoond) als kruistoets. **Kluis**: Pepperstone dec-2024 → heden en alle nieuwe live-data worden pas bekeken
   (niet als criterium, alleen als slotcontrole) nadat een hypothese alle andere eisen haalt.
5. **Kosten**: 0,32/3650 × prijs per trade, swap per nacht (long −0,766, short +0,251 per 3650), woensdag 3×.
6. **Uitkomst**: KANDIDAAT → voorstel observatie (geen orders) aan eigenaar; VOLGLIJST; AFGEVALLEN. Alles in
   `research/STRATEGIE_CATALOGUS.md`. De ronde wijzigt NOOIT risicolimieten of bot-code zonder akkoord.
7. **Rapport**: kort bericht aan de eigenaar na elke ronde + voortgangsgrafiek.
