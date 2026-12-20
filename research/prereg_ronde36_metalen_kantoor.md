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

## Uitslag (20-12-2026 14:40) — GEEN metaal goed genoeg
Lithium: alleen LIT.US (aandelen-ETF van lithiumbedrijven, geen lithiumprijs) bij de broker; niet getoetst.
A (IMF maand 1990–2024, jaar%/t): koper en zilver hebben géén trend (trend12 −1,5/−0,4 resp. 1,6/0,5); nikkel zwak
(trend6 5,3/1,1); cobalt het sterkst (trend3 11,9/1,9). Tegen-de-trend verliest overal.
B (broker dag, na spread + swap): beste = koper Donchian 55/20: t/m 2020 PF 1,17 (t 1,84), vanaf 2021 PF 0,94.
Koper trend12m PF 1,08/1,01. Zilver: alle regels PF ≤ 1,04. Nikkel: broker-historie pas vanaf 07-2023, alles PF ≤ 1,01.
Swap kost 3–4%/jaar op long-posities. Geen enkele regel haalt PF ≥ 1,30 in beide perioden.
