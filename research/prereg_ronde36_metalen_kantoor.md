# Pre-registratie ronde 36 — welk metaal is goed genoeg voor 'kantoor 2' (20-12-2026 14:20 NL, vóór de toets)

Opdracht eigenaar 20-12 13:47: lithium, nikkel, koper, zilver bekijken; welke werkt goed genoeg voor een eigen kantoor.
Lithium: geen symbool bij de broker en geen gratis historie (alleen GFEX-future in yuan) → niet toetsbaar, meld dat.

## A. Lange historie (IMF maand, 1990–2024): koper, nikkel, zilver
Dezelfde 7 regels/kosten/overslag als ronde 34. Alleen beschrijvend (welk soort model past).

## B. Broker-dagdata (wat de bot echt zou handelen): Copper, Nickel, XAGUSD
Regels (long/short, 1 eenheid, kosten = mediane brokerspread per wissel + swap per nacht volgens brokervoorwaarden):
D1 Donchian: in bij slot boven 55-dagen-hoog / onder 55-dagen-laag; uit bij 20-dagen tegengestelde grens.
D2 SMA50 boven/onder SMA200. D3 trend 12 mnd (teken 252-dagen-rendement), wekelijks bijgesteld. D4 idem 63 dagen.
Signaal op slot dag t, uitvoering op slot t+1.
Lat 'goed genoeg voor een kantoor' (regel eigenaar 17-12): PF na kosten ≥ 1,30 t/m 2020 ÉN vanaf 2021, plus t ≥ 1,65
over alles. Is er te weinig brokerhistorie vóór 2021, dan voor zilver de schone M1-data (2011–) en voor koper/nikkel
'onvoldoende historie' melden. Aantal varianten: 3 markten × 4 = 12 (teller).
