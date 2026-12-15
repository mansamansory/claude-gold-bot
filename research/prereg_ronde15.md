# Ronde 15 — VOORAF vastgelegd 15-12-2026 (vóór de eerste run)

Aanleiding: eigenaar 15-12 14:16 — akkoord op route B ("zolang consistent winst gemaakt wordt") en opdracht om
blijvend te zoeken naar een tactiek met echte voorsprong. Script: `research/ronde15.py`. Data/kosten/splitsing als
PROTOCOL.md. Teller +3.

## Hypothesen
- **H15A W3 na een weekendDALING — onafhankelijke herhaling.** In ronde 14 zagen we (niet vooraf gesteld) dat W3
  (short maandag) beter werkte als de koers ma +15 min LAGER stond dan vr 21:00 server: +0,072 R, t 2,3 (goud
  2003–2024). Die goudcijfers zijn dus al bekeken en tellen NIET als bewijs. Toets alleen op ongeziene data:
  (1) zilver 2003–2024 bruto: gem > 0 en t ≥ 1,65; (2) goud 2025-01 t/m 2026-10 (kluis, Forex Tester) gem > 0.
  Beide moeten → anders AFGEVALLEN.
- **H15B Liquiditeitsschok in dunne uren terugdraaien** (Nagel 2012, 'Evaporating liquidity'). Elk heel uur
  02:00–08:00 server (NY 19–01) op werkdagen: r = log-rendement van de laatste 60 minuten. sd = standaardafwijking
  van r op hetzelfde klokuur over de 20 voorgaande dagen. |r| > 3·sd → tegengesteld instappen, uit na 120 minuten.
  Kruistoets zilver bruto gem > 0.
- **H15F Aziatische overreactie keert om bij Westerse opening.** Per werkdag: a = rendement 01:30 → 09:00 server.
  a > +0,5·ATR20% (D1, vorige dag) → short 09:00 → 16:00 server; a < −0,5·ATR20% → long. Kruistoets zilver bruto
  gem > 0.

## Criterium (route A of route B, akkoord eigenaar 15-12 voor route B)
Route A: ontwikkeling gem > 0 en t ≥ vereiste t; validatie gem > 0; test gem > 0 en PF ≥ 1,10.
Route B: ontwikkeling t ≥ 2,58 én validatie t ≥ 1,65 én test t ≥ 1,65.
Plus kruistoets. Geslaagd → KANDIDAAT → eerst observatie in de bot (schaduw, geen orders), voorstel aan eigenaar.
