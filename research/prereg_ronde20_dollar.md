# Ronde 20 — goud en de dollar (VOORAF vastgelegd 15-12-2026, vóór de EURUSD-data bestaat)
Aanleiding: eigenaar 15-12 ("dollar-data koppelen"); idee uit YouTube 'Dollar Flip' (dollar beweegt eerst, goud
volgt). Data: gratis Dukascopy-EURUSD-M1 2003–nu (tools/export_dukascopy.py, waakhondvlag EXPORT_DOLLAR) + Forex
Tester goud/zilver. Alles in UTC. EURUSD omhoog = dollar zwakker. Script research/ronde20_dollar.py. Teller +2.

- **H20A dollar leidt (5 minuten)**: per 5-minutenvak (ma–vr): rE, rG = log-rendement EURUSD en goud over de
  afgelopen 5 min. z = r / sd(r over de 2.000 vorige vakken). |zE| > 2,5 én |zG| < 0,5 (de dollar bewoog fors, goud
  nog niet) → goud in de richting van EURUSD (EURUSD op → goud long), instap nu, uit na 15 minuten; daarna 3 vakken
  geen nieuwe instap. Kosten 0,32/3650 × prijs.
- **H20B dagdivergentie herstelt**: per UTC-dag: zG, zE = dagrendement / sd(60 vorige dagen). zG > +1 en zE < −1
  (goud steeg terwijl de dollar sterker werd) → volgende dag goud short; zG < −1 en zE > +1 → long. Van 21:00 UTC tot
  21:00 UTC de volgende handelsdag; kosten + 1 nacht swap.
Splitsing en criterium: PROTOCOL (ontw 2003–14, val 2015–19, test 2020–24; route A of B) + kruistoets: dezelfde regel
op zilver (bruto) gem > 0. Ontbreekt EURUSD voor een deel van de jaren, dan alleen de jaren met data; minder dan 8
jaar ontwikkeling → uitstel, geen oordeel.

## Aanvulling databron (16-12-2026, vóór de toets; regels en criterium ONGEWIJZIGD)
Dukascopy leverde in ruim een dag alleen 2026. Tweede gratis bron: HistData.com EURUSD M1 (Generic ASCII, EST zonder
zomertijd → +5 u = UTC), tools/export_histdata.py → data/histdata_EURUSD_M1_<jaar>.csv. Per jaar één bron (HistData
als aanwezig, anders Dukascopy). Gevolg voor H20A: HistData-minuten zijn biedkoersen van een andere aanbieder dan
het goud (Forex Tester); de 5-minutenvakken blijven gelijk. Kanttekening in de uitslag vermelden.
Tijdcontrole vóór de toets (16-12-2026): kruiscorrelatie 1-min-rendementen EURUSD×goud 2015 → winter piek lag 0, zomer
piek +60 min. HistData volgt dus New Yorkse tijd MÉT zomertijd; omzetting aangepast (America/New_York). Na correctie
piek op lag 0 in 2008, 2015 zomer en winter. Regels en criterium ongewijzigd.

## Uitslag (16-12-2026 19:25) — NIET GESLAAGD (vereiste t 3,72; route B dev ≥ 2,58, val/test ≥ 1,65)
EURUSD 2003-01-02 t/m 2024-11-29 (HistData, NY-tijd gecorrigeerd).
| | ontwikkeling 2003–14 | validatie 2015–19 | test 2020–24 | zilver bruto |
|---|---|---|---|---|
| H20A dollar leidt (5 min) | n 4.757, +0,0075 %, t 3,03 | n 1.575, −0,0064 %, t −1,87 | n 1.691, −0,0070 %, t −2,03 | +0,030 %, t 5,79 |
| H20B dagdivergentie | n 51, −0,07 %, t −0,42 | n 9, +0,01 % | n 29, +0,18 %, t 0,65 | −0,23 % |
H20A: bruto bestaat het effect (zilver), maar na kosten verdwijnt het na 2014 en wordt het negatief → niet bruikbaar.
H20B: te weinig gevallen, geen effect. Scriptfout (zilver-filter op jaar) hersteld vóór de uitslag; regels ongewijzigd.
