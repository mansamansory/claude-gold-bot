# Ronde 17 — goud/zilver-verhouding keert terug (VOORAF vastgelegd 15-12-2026, vóór de eerste run)

Mechanisme: goud en zilver zijn nauwe substituten; een extreme afwijking van hun verhouding wordt door
arbitrage/rebalancing deels hersteld. W1 (catalogus) testte een TREND-regel op de verhouding; dit is de
TERUGKEER-regel, alleen het goudbeen (de bot handelt goud). Script research/ronde17.py. Teller +1.

- **H17A**: dagslot (laatste M1 vóór 23:00 server). z = (ln(goud/zilver) − gemiddelde 60 dagen) / sd 60 dagen
  (t/m gisteren). z > +2 → goud short, z < −2 → goud long; instap 23:00 server, uit na 5 handelsdagen 23:00;
  geen nieuwe instap zolang een positie loopt. Kosten + swap.
Kruistoets: zilverbeen (tegengesteld: zilver long bij z > 2) bruto gem > 0.
Criterium: route A of route B (PROTOCOL.md) + kruistoets.
