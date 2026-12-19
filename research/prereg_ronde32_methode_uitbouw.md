# Pre-registratie ronde 32 — methode eigenaar verder uitbouwen (19-12-2026 19:40 NL, vóór de toets)

Opdracht eigenaar 19-12 19:35: "Ga verder met het uitbouwen van de methode." Kern = beste van ronde 30: H1 trendlijn langs
stijgende bodems + supportgebied, ALLEEN KOPEN, afwijzingscandle bij instap, doel 3R, max 48 H1-candles.
Omdat 2015–2024 voor deze familie al bekeken is, is er een nieuwe, nooit gebruikte eindtoets: goud 2025-01-01 t/m
2026-10-30 (Forex Tester). Daar wordt pas naar gekeken na de keuze.

## Nieuwe bouwstenen (aan/uit)
- I  instap: direct op de open (basis) / koopstop 0,1×ATR boven de high van de afwijzingscandle, 3 candles geldig.
- SL stop: onder de bodem L2 (basis) / onder de afwijzingscandle of trendlijn (laagste van de twee) − 0,1×ATR (krapper).
- M  beheer: geen / stop naar instap na +1R / stop naar instap na +1R én naar +1R na +2R.
- F  extra filter: geen / steile trendlijn (helling ≥ 0,05×ATR per candle) / rolwissel (een eerdere top ligt in het
     supportgebied ± 0,25×ATR) / M15-dubbele sweep (methode eigenaar: in de laatste 8 M15-candles na de laagste M15-low
     een latere M15-candle met hogere low, die de low van de candle ervoor doorprikt en een onderlont ≥ 50 % heeft).
2×2×3×4 = 48 varianten (tellen mee in de hypothesenteller).

## Keuze en toetsing
1. Keuze op 2003–2019, goud na kosten: hoogste t, n ≥ 150.
2. Controle 2020–2024 (al eerder bekeken voor deze familie, dus alleen een rem): gem > 0 en PF ≥ 1,15.
3. Eindtoets 2025-01 t/m 2026-10 (nooit gebruikt): gem na kosten > 0, t ≥ 1,65, PF ≥ 1,30, én 'boven de stijging':
   gem(trade − gemiddelde uurstijging van goud in dezelfde periode × uren in de trade) > 0.
4. Zilver (schoon) bruto gem > 0 op 2011–2024.
Slaagt alles → maandag als ONBEWEZEN demo-tactiek voorstellen (akkoord eigenaar). Faalt het → eerlijk melden.

## Uitwerking (vastgelegd vóór de toets, 19-12 19:50)
- Koopstop: trigger = high instapcandle + 0,1×ATR; geldig in de 3 candles erna; vulprijs = max(trigger, open). Raakt
  dezelfde candle ook de stop, dan telt het als verlies (voorzichtig).
- Beheer: stopverplaatsing geldt vanaf de candle ná het bereiken van +1R/+2R; stop en doel in dezelfde candle = stop.
- Rolwissel: een bevestigde top in de 240 H1-candles vóór L2 met waarde in [L2 − 0,25×ATR, zone + 0,25×ATR].
- M15-dubbele sweep: de 8 M15-candles die eindigen bij het sluiten van de H1-instapcandle.
- 'Boven de stijging': gemiddelde close-tot-close-rendement per H1-candle van goud in 2025-01 t/m 2026-10 × het aantal
  candles dat de trade openstond, afgetrokken van het trade-resultaat.
- Teller-naam: ronde32_methode_uitbouw, 48.

## Uitslag (19-12-2026 20:05) — NIET GESLAAGD
Gekozen op 2003–2019 (beste van 48): KOOPSTOP boven de afwijzingscandle + KRAPPERE STOP (onder candle/trendlijn), geen
beheer, geen extra filter. 2003–19 n 737, +0,056 %, t 2,20, PF 1,23 (beste tot nu toe op deze familie).
Controle 2020–24: n 209, +0,025 %, PF 1,10 (2020 alleen: 1,63) → onder de rem van 1,15.
Eindtoets 2025-01 t/m 2026-10 (nooit gebruikt): n 83, +0,147 %, PF 1,46, t 1,26; na aftrek stijging goud +0,094 %, PF 1,27.
Zilver bruto 2011–24: −0,044 % (PF 0,90). Faalt op: controle, t eindtoets, zilver.
Les: koopstop + krappere stop helpt duidelijk (t 1,21 → 2,20 op ontwikkeling); stopverplaatsing naar instap, steile lijn,
rolwissel en M15-dubbele sweep hielpen niet.
