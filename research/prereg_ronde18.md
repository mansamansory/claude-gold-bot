# Ronde 18 — VOORAF vastgelegd 15-12-2026 (vóór de eerste run)
Aanleiding: eigenaar 15-12 14:52 ("blijf onderzoeken, er zijn meer bronnen"). Script research/ronde18.py. Teller +2.

- **H18A Donchian-uitbraak M15** (bron: MQL5-blog 'We tested 1,321 gold strategies', de enige familie die daar
  buiten-steekproef het sterkst overeind bleef; parameters daar niet gegeven → hier vooraf gekozen, klassiek):
  M15-candles (servertijd). Slot > hoogste hoog van de 20 vorige candles → long op de open van de volgende candle;
  slot < laagste laag → short. Stop 2×ATR14(M15). Uit als de candle sluit voorbij het 10-candle-kanaal aan de andere
  kant (uit op de volgende open), op de stop, of na 5 dagen. Eén positie tegelijk; geen instap 23:45–01:30 server.
  R = resultaat / stopafstand, na kosten en swap. Splitsing en criterium: PROTOCOL (route A of B) + zilver bruto > 0.
- **H18B Shanghai-goudveiling (SGE-benchmark, sinds 19-04-2016)**: long goud 30 min vóór elke veiling (10:15 en
  14:15 Beijing = 02:15 en 06:15 UTC) tot 15 min erna (01:45→02:30 en 05:45→06:30 UTC), werkdagen. Mechanisme:
  Chinese fysieke inkoop met verplichte levering; premie Shanghai > Londen trekt arbitrage-aankopen naar de veiling.
  Splitsing (vooraf, omdat de veiling pas in 2016 begon): ontwikkeling 2016-05 t/m 2019, validatie 2020–2021,
  test 2022–2024. Criterium: route B (t ≥ 2,58 / 1,65 / 1,65) óf route A (ontw t ≥ vereiste t, val > 0, test > 0 en
  PF ≥ 1,10); kruistoets zilver bruto > 0 (SGE heeft ook een zilverbenchmark). Info: zelfde vensters 2010–2015
  (vóór de veiling bestond) als placebo.
