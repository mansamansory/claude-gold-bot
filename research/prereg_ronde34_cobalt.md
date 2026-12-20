# Pre-registratie ronde 34 — cobalt (USD) marktanalyse (20-12-2026 14:10 NL, vóór de toets)

Opdracht eigenaar 20-12 13:34: cobaltUSD onderzoeken, alle data ophalen, tactieken toetsen, richting en best passend
handelsmodel. Data: IMF Primary Commodity Prices PCOBA (LME spot, maandgemiddelde), 1981–2026-08; koper/nikkel ter
vergelijking. Broker (Pepperstone, 1723 symbolen): GEEN cobalt-symbool → niet verhandelbaar in deze bot.
Waarschuwing vooraf: maandGEMIDDELDEN geven kunstmatige autocorrelatie (~0,25 bij een random walk). Daarom: signaal op
maand t, positie over het rendement van maand t+1 → t+2 (één maand overslaan). Sinds 2025 staat de LME-prijs vaak stil
(40% maanden zonder beweging) → toets op 1990–2024.

## Regels (7, maandelijks, kosten 0,5% per eenheid positiewijziging; draaien long↔short = 1%)
S1 trend 12 mnd (long als 12-mnd rendement > 0, anders short) · S2 trend 6 mnd · S3 trend 3 mnd · S4 boven/onder
10-mnd gemiddelde (long/short) · S5 idem maar alleen long (anders vlak) · S6 terugkeer: tegen 3-mnd beweging in ·
B kopen en houden.
## Oordeel
Per regel: 1990–2007 en 2008–2024 apart. 'Werkt' alleen als gem > 0 in BEIDE perioden en t ≥ 1,65 over 1990–2024
(7 regels: teller). Ook S1 op koper en nikkel ter vergelijking. Autocorrelatie lag 1 en lag 2 (lag 2 is vrij van het
middelings-effect).
