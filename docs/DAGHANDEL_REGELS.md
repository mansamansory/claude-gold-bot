# Daghandel — poot DAG (opdracht eigenaar 16-12-2026) — ONBEWEZEN

Eén positie per handelsdag, van opening tot sluiting van de markt, in de richting van de dagtrend. Draait op het
**demo-account** én tegelijk in de **oefenarena** (alle 5 instapvarianten op papier). Code: `strategy/daghandel.py`;
instellingen: `config/settings.json` → `daghandel`; vooraf vastgelegd: `research/prereg_ronde22_daghandel.md`.

**Status: ONBEWEZEN.** Backtest ronde 22 (research/ronde22_daghandel.py): gekozen volgens de prereg = beste variant op
ONTWIKKELING = `londen_azie` (H22D), ontwikkeling t 2,79, validatie t −0,66, test t 0,49 → **0 van 5 varianten
geslaagd**. Hij draait omdat de eigenaar dat wil, niet omdat er een aangetoonde voorsprong is.

| Regel | Inhoud |
|---|---|
| Handelsdag | 18:00 NY (avond ervoor) → 17:00 NY, ma t/m vr. Max **één** DAG-trade per handelsdag (ook na een herstart: orders-tabel) |
| Richting | D1-trend in NY-dagen, alleen GESLOTEN D1-candles: slot > EMA20 > EMA50 = kopen; slot < EMA20 < EMA50 = verkopen; anders géén trade |
| Instap (`instap`) | `open` 18:05 NY · `londen` 03:00 NY · `newyork` 09:30 NY · `londen_azie` 03:00 NY als 18:00→03:00 NY mee met de trend · `newyork_nacht` 09:30 NY als 18:00→09:30 NY mee met de trend. Herkansing binnen 15 min als de order vóór verzending werd tegengehouden |
| Volume | vast **0,01 lot** (`volume_lot`, toegestaan 0,01–0,10) |
| Stop | koersafstand waarbij het verlies **€25 inclusief spread en commissie** is (EURUSD van de broker, anders `eurusd_fallback` 1,05); nooit meer dan 1,5% van de prijs. Geen vast doel (TP = 0) |
| Meeloopstop | onder +€25 netto blijft de stop op de originele plek; vanaf +€25 volgt de stop de beste koers op de originele stopafstand (eerste stap = break-even) en gaat **nooit** terug. Uitgevoerd bij de broker (elke minuut) |
| Uitstap | uiterlijk **16:50 NY** (vóór de dagpauze; nooit door de pauze of het weekend heen) |
| Dagverlies | max €25 per dag (volgt uit één trade per dag; daarnaast hard gecontroleerd) |
| Blokkade | opgeteld NETTO resultaat sinds de laatste vrijgave ≤ **−€50** → geen nieuwe DAG-trades + Telegram-melding, tot de eigenaar **/dag_vrijgeven** stuurt (teller begint dan opnieuw bij €0) |
| Status | **/dag**: variant, vandaag, opgeteld sinds vrijgave, geblokkeerd ja/nee |

Blijft gelden (gewone engine): nieuws-blackout, spread, max botposities (DAG telt mee voor het plafond van 3),
drawdown/veiligheidsstop, pauze, marge, demo-accountcontrole vlak vóór elke order, live-blokkade (AUTO_LIVE geblokkeerd).
**Winststop en winstbescherming raken DAG-posities nooit aan** (DAG heeft zijn eigen meeloopstop).

Oefenarena (familie DAG): precies 5 vaste papieren spelers, één per instapvariant; stop 0,7% van de prijs, meeloopstop
vanaf +1 R op 1 R afstand, uit 16:50 NY. Basis = de variant uit `daghandel.instap`. Geen evolutie: alle 5 worden naast
elkaar gemeten.

## Poot AIDAG — eigen AI-daghandelpositie (besluit eigenaar 16-12-2026 16:22) — ONBEWEZEN

Zelfde regels als DAG, maar de **AI kiest zelf moment en richting** (veld `daghandel` in het AI-besluit) in plaats van
de D1-trend en een vast instapmoment. Code: `strategy/ai_daghandel.py` (gebruikt de mechaniek van `DagLeg`);
instellingen: `config/settings.json` → `ai_daghandel`. Volledige uitleg en de verhouding tot de gewone AI:
docs/AI_REGELS.md.

| Regel | Inhoud |
|---|---|
| Handelsdag | 18:00 NY → 17:00 NY, ma t/m vr. Max **één** AIDAG-trade per handelsdag (orders-tabel, ook na een herstart). DAG en AIDAG tellen elkaar niet mee |
| Instap | Wanneer de AI `daghandel` BUY/SELL kiest, alleen **vóór 12:00 NY** (`laatste_instap_ny`); niet in de dagpauze of het weekend |
| Richting | De **sterkste** van koop_score/verkoop_score; regels R1 (score ≥ 0,65 en ≥ 0,20 marge) en R2 (≥ 1 concrete kans) moeten gelden |
| Volume / stop / meeloop / uit | Als DAG: 0,01 lot · €25 incl. spread en commissie · geen TP · vanaf +€25 netto meeloop op de originele afstand, nooit terug · uiterlijk **16:50 NY** |
| Dagverlies | max €25 per dag |
| Blokkade | **eigen** teller: opgeteld NETTO sinds vrijgave ≤ **−€50** → geen AIDAG-trades + melding, tot **/aidag_vrijgeven** (teller opnieuw bij €0). Staat los van de DAG-blokkade |
| Status | **/aidag** (ook de keuzes van de AI: hoe vaak BUY/SELL gekozen en hoe vaak uitgevoerd) |
| Meting | Eigen poot `AIDAG` in /bewijs (n · gem R · keuzes), dashboard, telefoon en filter 'Winst & verlies sinds start' |

Gewone engine-controles gelden (nieuws, spread, max botposities — AIDAG telt mee voor het plafond van 3 —, drawdown,
pauze, marge, demo-check, live-blokkade). Winststop en winstbescherming raken AIDAG nooit aan. Staat de AI-trader uit
of op de rem, dan komt er ook geen AIDAG-keuze.
