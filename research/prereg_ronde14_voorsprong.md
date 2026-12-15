# Ronde 14 — onderzoek naar een echte instapvoorsprong (VOORAF vastgelegd 15-12-2026, vóór de eerste run)

Aanleiding: verzoek eigenaar 15-12 13:54 ("ga met die bottleneck aan de slag … verbeter de huidige tactieken met nieuwe
insteken en informatie"). Script: `research/ronde14_voorsprong.py`. Na de run worden regels NIET meer bijgesteld.

## Waarom deze vijf
Na 144 getoetste hypothesen is duidelijk: losse 'chart-regels' (SMC, EMA, RSI, sessie-uitbraken) hebben op goud
na kosten geen voorsprong. Deze ronde kijkt daarom naar (1) wat de AI live feitelijk doet, (2) de enige tactieken met
enig bewijs (G1, W3, binnen-dag-uitbraak) en (3) informatie die we nog nooit gebruikten (tickvolume, zilver als
gelijktijdige marktinformatie).

## Data, kosten, splitsing (zoals PROTOCOL.md)
Forex Tester M1 bid, servertijd = New York + 7 u. Ontwikkeling 2003–2014, validatie 2015–2019, test 2020–2024.
Kluis (2025–2026 en live) wordt niet gebruikt. Kosten 0,32/3650 × prijs per trade; swap per nacht long −0,766,
short +0,251 per 3650 × prijs (woensdag 3×). Zilver opgeschoond (minuten > 20% van mediaan weg), bruto.

## Hypothesen
- **H14A AI-kernregel 'mee met het uur-regime'** (wat de lokale AI live doet: urenlang SELL omdat "trend uur/dag
  BEARISH"). Elk kwartier (minuut :02) ma–vr, niet tussen 23:45 en 01:30 server (pauze/heropening): als er geen
  positie is, instap in de richting van het H1-regime (EMA50/200 met hysterese, exact `strategy/regime_r.regimes`,
  op de laatst afgesloten H1-candle). Stop 0,3% van de instapprijs, doel 1,5× de stop (de stop/doel die de AI live
  kiest), max 24 uur; raken stop én doel in dezelfde minuut → stop. Eén positie tegelijk. Uitkomst in R.
  Kruistoets: zelfde regel op zilver bruto, gem > 0.
- **H14B G1 met volatiliteitsschaling** (Moreira & Muir 2017, 'volatility-managed portfolios'). G1 exact als
  edge_scan6 (koop vr 21:00, verkoop ma 01:30 server). Gewicht w = mediaan(σ26 in ontwikkeling) / σ26, begrensd
  0,5–2, met σ26 = standaardafwijking van de 26 voorgaande G1-weekenden. Criterium (geen richting-, maar
  rendement/risico-toets): Sharpe per trade (gem/sd) van geschaald > ongeschaald in ontwikkeling, validatie én test,
  en op zilver bruto.
- **H14C W3 alleen na een weekendstijging** (mechanisme W3: maandag geeft de weekendstijging terug). W3 exact als
  edge_scan_w (short 15 min na de eerste maandag-minuut tot het slot van de maandag-serverdag, R in ATR20-D1),
  alleen als de instapprijs hoger ligt dan de prijs vr 21:00 server. Kruistoets zilver, gem > 0.
- **H14D Binnen-dag-uitbraak met volumebevestiging** (nieuwe informatie: tickvolume). H4 exact als edge_scan8
  (gisteren binnen eergisteren; vandaag mee met de eerste doorbraak, uit om 23:00 server), alleen als het tickvolume
  van de 60 minuten t/m de doorbraakminuut ≥ 1,5 × de mediaan van het uurvolume van datzelfde klokuur over de 20
  voorgaande handelsdagen (geen vooruitkijken). Kruistoets: zilver met hetzelfde filter als het zilver-tickvolume
  bruikbaar is (≥ 50% van de dagen meer dan 10 verschillende minuutwaarden); anders moeten LONG en SHORT in de
  ontwikkeling beide > 0 zijn.
- **H14E Zilver-divergentie: goud volgt zilver** (nieuwe informatie: gelijktijdige zilverkoers). Elk heel uur
  10:00–23:00 server (03–16 NY): d = 60-minutenrendement zilver − goud (log), z = d / sd(d over de 280 voorgaande
  metingen). z > 2 → goud long, z < −2 → goud short, uit na 60 minuten. Kruistoets (zilver is hier de bron):
  LONG en SHORT in de ontwikkeling beide > 0.

## Criterium (bindend, ongewijzigd protocol)
Teller +5. Ontwikkeling gem > 0 en t ≥ vereiste t (teller); validatie gem > 0; test gem > 0 en PF ≥ 1,10; kruistoets
gehaald. H14B: zie boven. Wie alles haalt → KANDIDAAT → alleen observatie (geen orders) en voorstel aan eigenaar.

## Route B (alleen informatief, voorstel voor toekomstige rondes)
Een echte voorsprong is meestal klein maar consistent. Daarom rapporteren we ook: ontwikkeling t ≥ 2,58 én
validatie t ≥ 1,65 én test t ≥ 1,65 (drie onafhankelijke tijdvakken). Kans dat een nul-regel dit toevallig haalt
≈ 0,005 × 0,05 × 0,05 = 1,25·10⁻⁵ per hypothese; over 150 hypothesen ≈ 0,2%. Dit telt in deze ronde NIET mee.
