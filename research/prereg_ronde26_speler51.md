# Pre-registratie ronde 26 — oefenarena-kandidaat speler 51 (16-12-2026 17:35 NL, vóór de toets)

Aanleiding: eigenaar 17:29 "Speler 51 is kandidaat … kan je dit onderbouwen en als dit een bruikbare strategie is ook
deze gebruiken". Arena-stand bij kandidaatstelling: 32 oefentrades, +3,76 R (gem +0,12 R, t ≈ 0,9), 17 winst,
allemaal op 15/16-12 terwijl goud ~2,6 % daalde. Arena-oordeel (30 vooruit-trades, t ≥ 2) loopt los hiervan door.

Regel (letterlijk uit arena_spelers id 51): kracht 1m (k1) < −0,10 → SELL; stop 0,3 % van de prijs; doel 1,0× stop;
uiterlijk na 30 min sluiten. Eén positie tegelijk (zoals in de arena).

Historische benadering op M1-candles (ft_XAUUSD_M1.csv):
- k1 = (close_t − close_{t−1 min}) / (ATR14 van M5 × √(60/300)); ATR14 M5 = gemiddelde true range van de laatste 14
  afgeronde M5-candles. Alleen als de vorige M1-candle precies 1 min eerder ligt.
- Instap: open van de volgende M1-candle. Stop/doel intrabar; raken beide in één candle → stop (conservatief).
  Sluiten op de close van de candle waarin 30 min verstreken is.
- Kosten: 0,32/3650 × prijs per trade (protocol); geen swap (intraday, max 30 min; trades over 23:00 NY tellen gewoon).
- Splits: dev 2003–2014, val 2015–2019, test 2020–2024.

Hoofdtoets (route B): dev t ≥ 2,58 én val t ≥ 1,65 én test t ≥ 1,65, telkens gem R > 0. Zilvercheck (XAGUSD, zelfde
regel) moet hetzelfde teken hebben.
Vergelijkingen (geen eigen slaagcriterium): 'altijd SELL' met dezelfde uitstap (laat zien of k1 iets toevoegt boven
gewoon short zijn), en de spiegel 'k1 > +0,10 → BUY'.
Uitkomst: geslaagd → voorstel aan eigenaar (nooit automatisch activeren). Niet geslaagd → speler 51 blijft alleen in
de arena; geen gebruik in AI of bot.
