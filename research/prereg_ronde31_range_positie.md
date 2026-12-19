# Pre-registratie ronde 31 — positie in de range (24u / 12u / 4u / 15m) (19-12-2026 19:20 NL, vóór de toets)

Aanleiding: Claude-dagreview 18-12 (197 schaduwmetingen AI, één daalbeweging): SELL in het midden van de dagrange
10/33 doel, SELL bij de randen 139/139, BUY in de bovenste 30 % 0/22. Opdracht eigenaar 19-12: "Ga aan de gang met
advies. En backtest ook op 24h 12h 4h 15m."

## Vraag
Voorspelt de plaats van de koers in de range van de afgelopen W (W = 24 u, 12 u, 4 u, 15 min) de uitkomst van een
trade met de vaste opzet van de AI-schaduwmeting?

## Opzet (vast)
- Data: Forex Tester XAUUSD M1 (bid, GMT) 2003-05 t/m 2026-10 (data/ft, md5 852d9ea9…).
- Instapmoment: elk heel uur (slot van de H1-candle, UTC), op de slotkoers van de laatste M1-candle. Weekend en
  ma-ochtend vóór de eerste 24 u data overgeslagen (range moet volledig zijn).
- Positie p = (slot − laagste low over W) / (hoogste high over W − laagste low), M1-candles van de laatste W.
- Vakken: laag p < 0,3 · midden 0,3 ≤ p < 0,7 · hoog p ≥ 0,7.
- Trade: BUY en SELL apart. Stop 0,5 % van de instapprijs, doel 2 × stop (gelijk aan de AI-oefentrades ±18,4/36,8 USD).
  Uit bij stop/doel op M1 (beide in dezelfde minuut → stop), anders na 48 u op de slotkoers.
- Kosten: 0,32 USD per trade bij 3650 USD (zelfde als rondes 29/30), als fractie van de prijs.
- Per (W, kant, vak) één positie tegelijk: een nieuwe instap pas na het uitstappen van de vorige.
- Uitkomst in R (na kosten). Per cel: n, gem R, t, PF, % doel.

## Hypothesen (4 vensters × 2 kanten × 3 vakken = 24, alle 24 in de hypothesenteller)
H31: het gem R van een cel ≠ 0 na kosten.

## Beslisregel (beleid eigenaar 17-12 + PROTOCOL)
Een cel 'heeft voorsprong' alleen als: PF ≥ 1,30 in t/m 2020 ÉN in vanaf 2021, gem R > 0 in beide, en |t| over het
geheel ≥ de vereiste t van de hypothesenteller. Anders: geen voorsprong (alleen informatief).
Ook gerapporteerd (informatief, geen beslissing): verschil hoog-vak SELL vs midden-vak SELL en laag-vak BUY vs
hoog-vak BUY per venster; en hetzelfde voor 2026 apart (lijkt het meest op de schaduwmetingen).
Geen regelwijziging aan de bot uit deze ronde zonder akkoord eigenaar (wijzigingsstop tot evaluatie ~24-12).
