# Ronde 44 — voorregistratie: filters op AI-instappen (opdracht eigenaar 24-12-2026 16:14)

Vastgelegd **vóór** er ook maar één nieuwe trade is bekeken. Aanleiding: de evaluatie van 24-12-2026 (81 AI/AIB-oefentrades,
17-12 19:41 → 24-12 08:00 UTC). Die week heeft de hypothesen OPGELEVERD en mag ze dus NIET toetsen.

## Hypothesen (3 → teller +3 bij de eerste run)
- **H44A** — AI/AIB-instappen met de koers in het **midden van de dagrange** (positie 0,30–0,70) hebben een hogere gem. R dan
  de overige instappen.
- **H44B** — AI/AIB-instappen met de reden **"bij de top van vandaag"** (SELL) / **"bij de bodem van vandaag"** (BUY)
  hebben een lagere gem. R dan de overige instappen.
- **H44C** — AI/AIB-instappen tussen **08:00 en 12:00 UTC** hebben een lagere gem. R dan de overige instappen.

## Data
- Alleen AI- en AIB-trades die **openen na 24-12-2026 16:30 UTC** (ongezien). Bron: `ai_decisions` (status `instap`, veld
  `beeld` voor positie in dagrange en tijd, veld `reden` voor de tekst) gekoppeld aan `orders`/`trades`. R = netto
  resultaat / (|instap − stop| × volume × 100).
- AI en AIB samen, maar een instap van AIB binnen 30 min na een AI-instap in dezelfde richting telt als **dezelfde
  gebeurtenis** (gemiddelde R van beide), om dubbeltelling te voorkomen.
- Toets pas als er **≥ 100 ongeziene gebeurtenissen** zijn, en minstens 20 in de kleinste groep; anders "te weinig".

## Toets
- Welch-t op het verschil in gem. R (groep vs. rest). Vereiste t = `research/teller.py` na registratie (nu ≈ 3,9).
- Een filter mag alleen worden voorgesteld als t ≥ vereiste t **én** het effect in beide richtingen van de markt (dalende
  én stijgende weken, regime volgens `beeld.trend.dag`) hetzelfde teken heeft. Daarna nog de poort van de eigenaar:
  PF na kosten ≥ 1,30 t/m 2020 én vanaf 2021 geldt voor echt geld; dit is demo.
- Geen wijziging aan de AI-regels zonder akkoord eigenaar; bevriezing (3 maanden of 100 trades) blijft gelden.

## Wat níét mag
- Drempels (0,30/0,70, 08–12 UTC, de reden-teksten) achteraf verschuiven.
- De week van 17–24 december meetellen.
