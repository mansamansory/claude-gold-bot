# Handelsbegrippen — wat het is, wanneer het helpt, en wat ONS onderzoek zegt

Opgesteld 15-12-2026 op verzoek van de eigenaar. "Ons onderzoek" verwijst naar research/STRATEGIE_CATALOGUS.md
(alle tests vooraf vastgelegd, met kosten, getoetst op 2003-2026). Wat de bot zelf uitrekent staat in
strategy/marktstructuur.py en gaat elk kwartier naar de AI (blok "marktstructuur").

## 1. Marktstructuur
| Begrip | Wat het is | Wanneer nuttig | Ons onderzoek |
|---|---|---|---|
| Swing high / swing low | Top/bodem met aan beide kanten lagere toppen/hogere bodems (bot: 2 candles elk kant) | Basis voor alle structuur, stops en doelen | — |
| HH/HL, LH/LL | Hogere toppen + hogere bodems = opwaartse structuur; lagere = neerwaarts | Richting bepalen per tijdvak (M5/M15/H1) | Trendvolgen over dagen: alleen positief in de goudhausse, swap eet het op |
| BOS (break of structure) | Slot voorbij de laatste swing in de trendrichting → trend gaat door | Instappen MET de trend na een terugval | Losse BOS-regels nog niet apart getest → nu vooraf vastgelegd (ronde 13) |
| CHoCH (change of character) | Eerste slot tegen de structuur in → mogelijk begin van omslag | Waarschuwing om winst te nemen; voorzichtig tegen de trend in | SMC (sweep+CHoCH+FVG) samen: profit factor 0,89 → afgevallen |
| Liquiditeit / sweep / stop hunt | Prijs prikt door een duidelijke top/bodem (waar stops liggen) en sluit terug | Teken dat grote partijen orders vulden; vaak keerpunt | Londen-sweep van Azië, vorige-dag-sweep, H4-sweep, dubbele sweep: allemaal negatief na kosten |
| FVG / imbalance | Gat tussen candle 1 en 3 dat candle 2 niet overlapt; prijs keert er vaak naar terug | Doel of instapzone bij terugval | Onderdeel SMC-test (afgevallen) |
| Order block | Laatste tegengestelde candle vóór een krachtige beweging | Zone voor terugval-instap | Niet apart bewezen; vergelijkbaar met FVG |
| Support / weerstand | Prijsniveaus waar eerder werd gekeerd (dagtop/-bodem, ronde getallen) | Stops erachter, doelen ervoor | Bot geeft niveaus vandaag/gisteren/24 u door |
| Premium / discount | Boven/onder het midden van de recente range | Kopen in discount, verkopen in premium | Niet getest |
| Breakout / fakeout | Uitbraak die doorzet / die direct terugvalt (= sweep) | Fakeouts zijn vaak beter tegen in te handelen dan uitbraken mee | 4-uursrange-scalp: afgevallen |
| Pullback / retest | Terugval naar een gebroken niveau voordat de trend doorgaat | Betere instapprijs, kleinere stop | Onderdeel ronde 13 (BOS-terugval) |

## 2. Candles en kracht
| Begrip | Wat het is | Wanneer nuttig | Ons onderzoek |
|---|---|---|---|
| Body / lont (wick) | Lichaam = open→slot; lont = uitschieters | Lange lont tegen de beweging = afwijzing | — |
| Doji | Open ≈ slot: besluiteloosheid | Na een lange beweging: opletten | 12 candlepatronen: afgevallen |
| Hamer / shooting star (pin bar) | Kleine body, lange lont aan één kant | Afwijzing op een belangrijk niveau | Afgevallen als losse regel |
| Engulfing | Candle die de vorige volledig omsluit, tegengestelde kleur | Omslagteken na een beweging | Afgevallen als losse regel |
| Inside bar | Candle binnen de range van de vorige | Opbouw vóór uitbraak | Afgevallen als losse regel |
| Climax-candle | Zeer grote candle na een lange beweging | Uitputting? | Omkeer na climax: −0,01 / −0,26 / −0,18 R → afgevallen |
| Verzwakking / uitputting | Bodies krimpen in de bewegingsrichting, lonten ertegen, eerste candle tegen | Winst beschermen; omslag voorbereiden | Bot meet dit (candlekracht); omslag-instap nu vooraf vastgelegd (ronde 13) |
| Momentum / divergentie | Prijs maakt nieuwe top maar de kracht (bv. RSI) niet | Waarschuwing voor omslag | Niet apart getest |

## 3. Tijd en nieuws (zie research/tijdprofiel.py, 2003-2026 M1)
| Begrip | Wat het is | Ons meetresultaat |
|---|---|---|
| Sessies | Azië (NL 00-08), Londen (NL 08-17), New York (NL 14-23) | Drukste uren: NL 14-17 (NY 08-11), ~2× gemiddelde beweging; daar ontstaat ~25% van de dagtoppen en -bodems |
| Killzones | De drukke openingsuren van Londen/NY | Londen-opening matig (NL 08-09); NY 08:30 (data) en 09:30 (beurs) het sterkst |
| Dagpauze / heropening | NL 23-00 geen handel; om 00:00 heropening | Om 00:00 vaak dagtop/-bodem (deels door de gap) |
| Nieuws (NFP, CPI, FOMC) | Banen, inflatie, rente VS | NFP-uur 2,1×, CPI-uur 1,6× zoveel beweging; RICHTING was niet te voorspellen (ronde 12C afgevallen) |
| Londen-fix | Goudprijs-vaststelling 10:30 en 15:00 Londen | Effect verdwenen na 2015 (ronde 12B) |

## 4. Handelsstijlen
| Stijl | Houdduur | Wanneer zinvol | Kanttekening |
|---|---|---|---|
| Scalping | seconden–minuten | Bij lage kosten en snelle uitvoering | Kosten (spread+commissie ≈ 0,01% per trade) wegen zwaar; onze scalp-tests negatief |
| Daytrading | minuten–uren | Drukke uren, duidelijke structuur | AI-poot werkt hier (elk kwartier) |
| Swingtrading | dagen | Trend op H4/D1 | Swap kost geld per nacht |
| Positietrading | weken+ | Fundamenten | Niet in deze bot |

## 5. Risico en meten
| Begrip | Wat het is |
|---|---|
| R | Risico van één trade (afstand instap → stop). +2R = twee keer het risico gewonnen |
| Risk:reward | Doel ÷ stop (bv. 1:2) |
| Positiegrootte | Lot zo kiezen dat de stop precies het gekozen % (nu 2%) kost |
| Breakeven / trailing stop / gedeeltelijk sluiten | Stop naar instap, meeschuiven, of een deel van de winst nemen |
| Winstbescherming (bot) | AI-positie ≥ €50 netto + aanwijzing (30% terugval, M5-verzwakking of M5-breuk tegen) + M1-bevestiging → sluiten |
| Spread / commissie / swap / slippage | Kosten: verschil bied-laat, vaste vergoeding per lot, nachtrente, afwijking bij uitvoering |
| Winstpercentage, profit factor, verwachting | % winnende trades; winst÷verlies; gemiddelde R per trade (alleen dit laatste telt écht) |
| Drawdown | Grootste daling vanaf een top (bot stopt bij 15%) |
| Overfitting | Regels die het verleden perfect passen maar niet de toekomst → daarom dev/val/test en de hypothesenteller (t ≥ 3,57) |
| Backtest / forward test / demo | Verleden nagerekend / vooruit gemeten / echt uitgevoerd met nepgeld |

## Hoe de bot dit gebruikt
- De AI krijgt elk kwartier per tijdvak (M5/M15/H1): structuur, laatste top/bodem, BOS/CHoCH, sweep, open FVG's en
  candlekracht + het tijdsprofiel van dit uur + nieuws en agenda (alle landen, High/Medium).
- Het zijn AANWIJZINGEN, geen zekerheden: geen van deze begrippen had in ons onderzoek op zichzelf een voorsprong
  na kosten. Of de AI ze goed combineert, meet de leerlus (schaduwmetingen + /bewijs).
