# Ronde 25 — instapregel 'uur-sweep' (VOORAF vastgelegd 16-12-2026, vóór de eerste run)
Opdracht eigenaar 16-12 16:30: hoogste high / laagste low van het laatste uur; inzoomen op M15; overschrijdt de koers
de laagste lijn en komt hij terug → BUY, de hoogste lijn en terug → SELL; letten op staartjes en hoe lang de daling/
stijging al duurt; minimale winst €50; stop schuift mee vanaf €50 winst richting het doel; eerst backtesten.
Script: research/ronde25_uursweep.py. Goud + zilver M1 (Forex Tester) tot 2024-12-01. Splitsing 2003–14 / 15–19 / 20–24.

## Regel (BUY; SELL gespiegeld)
Referentie = laatste GESLOTEN H1-candle (hoog H, laag L). In het volgende uur: de eerste M15-candle met low < L en
slot > L (doorbraak + terugkeer) geeft BUY op de open van de volgende M15-candle. Max één signaal per uur.
Stop = laagste punt van die M15-candle minus 0,05 × ATR14(M15), minimaal 0,15% van de prijs.
'€50' wordt vertaald naar 1 R: bij de AI-positiegrootte (0,6% risico op ±€8.100) is 1 R ≈ €50.
Doel = 2 R (≥ €50 winst, ±€100). Meeloopstop: vanaf +1 R volgt de stop de beste koers op 1 R afstand (eerst break-even,
alleen richting doel). Uit op stop/doel (M15 high/low; eerst de stop bij twijfel) of na 48 uur. Eén positie tegelijk.
Kosten 0,32/3650 × prijs per trade, swap per nacht (woensdag 3×).

## Hypothesen (3; teller +3)
- H25A basis: alleen doorbraak + terugkeer.
- H25B staartje: + het staartje voorbij de lijn (onder L bij BUY) is minstens 50% van de M15-range (duidelijke afwijzing).
- H25C uitgeputte beweging: + vóór het signaal sloten minstens 3 opeenvolgende H1-candles lager (BUY) / hoger (SELL)
  — 'hoelang is de daling of stijging aanwezig'.

## Criterium
Route A (vereiste t van de teller) of route B (ontw t ≥ 2,58, val t ≥ 1,65, test t ≥ 1,65), én zilver (bruto) gem > 0.
Een geslaagde variant wordt KANDIDAAT en gaat als concrete instapregel naar de AI (code-gecontroleerd); zonder slagen
wordt de regel alleen als 'kans' aan de AI getoond (context, geen instapverplichting) en blijft hij in de oefenarena.
