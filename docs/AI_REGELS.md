# Regelboek AI-trader (besluit eigenaar 16-12-2026)

Doel: de AI handelt autonoom op de demo, maar **puur binnen vaste regels** — minder onnodige conclusies, meer
consistentie. De code dwingt elke regel af; een voorstel dat een regel breekt wordt niet uitgevoerd en in
`ai_decisions.status` vastgelegd als `regel R…`. Instellingen: `config/settings.json` → `ai_trader.regels`
(alleen strenger maken zonder akkoord eigenaar).

**Wat de AI NIET meer krijgt:** signalen en open posities van de andere poten (G1/W3/R/S1/DAG) en nieuwskoppen.
Wel: koersen/candles, actuele trend (elke tick), niveaus, marktstructuur, kansenlijst, tijdsprofiel, de vaste
economische agenda, eigen posities en eigen gemeten resultaten.

| Regel | Inhoud |
|---|---|
| R1 | Sterkste score ≥ 0,65 én ≥ 0,20 hoger dan de andere kant (geen muntworp) |
| R2 | Minstens 1 concrete, door de code berekende kans in die richting ('kansen') |
| R3 | Max 3 open AI-posities in dezelfde richting |
| R4 | Minstens 30 minuten tussen twee AI-instappen |
| R5 | Spread ≤ 0,50 USD |
| R7 | Geen positie tegen de eigen open AI-posities in (16-12: 8 BUY's verloren terwijl de SELL's tegelijk wonnen) |
| R6 | Dagstop: na −3 R gerealiseerd AI-resultaat op een UTC-dag geen nieuwe instappen tot morgen |

Bestaande regels blijven: 60 min afkoelen na een stop; richting 4 uur dicht na 3 stops op rij; nieuws-blackout en
risicocontrole van de engine; 0,6% risico per positie, max 6% samen, max 10 posities; stop minimaal 'middel';
koers niet weggelopen (> 0,25 × stop); live-blokkade en demo-accountcontrole vóór elke order.

Daghandel (poot DAG, 16-12-2026) heeft een eigen regelboek: docs/DAGHANDEL_REGELS.md (staat los van de AI).
