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

Bestaande regels blijven: richting 1 uur dicht na 3 stops op rij (afkoelen na een stop is uit sinds 16-12 17:10, eigenaar: schaduwmeting liet zien dat het vooral winnende instappen tegenhield); nieuws-blackout en
risicocontrole van de engine; 0,6% risico per positie, max 6% samen, max 10 posities; stop minimaal 'middel';
koers niet weggelopen (> 0,25 × stop); live-blokkade en demo-accountcontrole vóór elke order.

Daghandel (poot DAG, 16-12-2026) heeft een eigen regelboek: docs/DAGHANDEL_REGELS.md (staat los van de AI).

## Eigen AI-daghandelpositie — poot AIDAG (besluit eigenaar 16-12-2026 16:22) — ONBEWEZEN

Naast zijn gewone trades mag de AI **één keer per handelsdag** zelf moment en richting kiezen voor één eigen
daghandelpositie onder de DAG-regels. Hij doet dat met het veld `"daghandel": "BUY" | "SELL" | "NIETS"` in zijn
gewone besluit (verplicht in het Ollama-schema; ontbreekt het toch of is het onzin → NIETS). Code:
`strategy/ai_daghandel.py`; instellingen `config/settings.json` → `ai_daghandel`.

| Regel (code) | Inhoud |
|---|---|
| Max 1 per handelsdag | Handelsdag 18:00 NY → 17:00 NY, ma-vr; geteld via de orders-tabel (`CGB-AIDAG-…`), overleeft een herstart |
| Instapvenster | Alleen tot `laatste_instap_ny` (12:00 NY, zomer-/wintertijd automatisch) — daarna geen tijd meer tot 16:50 NY; nooit in de dagpauze of het weekend |
| Richting | Moet gelijk zijn aan de **sterkste** van koop_score/verkoop_score, en **R1** + **R2** moeten gelden |
| Positie | Vast 0,01 lot · stop = €25 verlies incl. kosten · geen vast doel · meeloopstop vanaf +€25 · uit uiterlijk 16:50 NY (zelfde mechaniek als DAG) |
| Blokkade | Eigen boekhouding; opgeteld ≤ −€50 sinds vrijgave → geblokkeerd tot **/aidag_vrijgeven**; status **/aidag** |

**Los van de gewone AI:** AIDAG telt niet mee voor max_posities, R3, R4, R6, R7, het AI-risicoplafond of de
AI-daglimiet, en de gewone AI-posities tellen niet mee voor AIDAG (R7 blokkeert AIDAG nooit; AIDAG blokkeert geen
gewone AI-instap). Afkoelen en 'richting dicht' gelden alleen voor de gewone AI. Wel via de gewone engine: nieuws-
blackout, spread, max botposities (AIDAG telt, net als DAG, mee voor het plafond van 3), dag-/drawdownlimiet,
pauze, marge, demo-accountcontrole en live-blokkade. Winststop en winstbescherming raken AIDAG nooit aan.

**Meting:** `ai_decisions.daghandel` (keuze) en `ai_decisions.daghandel_status` (instap / regel R1… / na 12:00 NY /
al gehandeld / geblokkeerd / verlopen …); trades als eigen poot AIDAG in /bewijs, dashboard en resultaatgrafiek.

## Verliespauze (eigenaar 16-12-2026 22:59)
Na te veel verlies stopt de AI 25 minuten met kijken én handelen, en begint daarna met een frisse blik (de eerste
beoordeling na de pauze krijgt als aanleiding: 'opnieuw en onbevooroordeeld kijken'; de verliesgeschiedenis begint
opnieuw). Te veel verlies = 2 verliezende AI/AI-daghandel-trades op rij, of samen ≥ 2R verlies binnen 2 uur.
De pauze blijft staan na een herstart. Instellingen: ai_trader.verliespauze.

## Twee AI-varianten naast elkaar (eigenaar 17-12-2026)
- **Variant A (poot AI):** het actuele werkboek (bijgewerkt door het nachtadvies) + trendregel: bij hogere toppen én
  bodems op H1 met de trend mee kopen bij een kleine terugval (spiegelbeeld bij verkopen).
- **Variant B (poot AIB):** het oorspronkelijke, ruimere werkboek v1, zonder trendregel.
Beide handelen op demo met hetzelfde model, marktbeeld, regels R1–R8, stops en verliespauze; elk eigen posities
(A max 10, B max 5), elke positie max 0,5% risico, samen max 6%. B vraagt nooit tegelijk met A. Ordercommentaar
CGB-AI-… / CGB-AIB-…; in de grafiek 'AI' en 'AI-B'. Vergelijking: per poot in /api/resultaat en de dagrapportage.

## Aanscherping 17-12-2026 (eigenaar, na extern advies)
- Maximaal 1 open positie per AI-variant (A en B elk 1), pauze van 60 min na elk AI-verlies terug (naast de
  verliespauze van 25 min na te veel verlies). Geen "verlies terugwinnen" meer als reden voor extra posities.
- DAG en AI-daghandel staan uit (afgekeurd, PF ≤ 1,07 t/m 2020); G1/W3 alleen meten (PF 0,79–1,14 op brokerdata).
- Een regel handelt pas bij PF ≥ 1,30 na kosten t/m 2020 én vanaf 2021.
