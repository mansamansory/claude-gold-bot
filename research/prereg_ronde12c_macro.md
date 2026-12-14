# Vooraf vastgelegd — ronde 12C: goud rond Amerikaanse banen- en inflatiecijfers (14-12-2026, vóór enige test)

Datums: research/data/macro_dates.json — officiële BLS-archieven (Employment Situation = NFP, Consumer Price Index =
CPI), 264 publicaties elk, 2003–2024 (+ jan 2025). Publicatie altijd 08:30 New Yorkse tijd.
Data: Forex Tester M1 XAUUSD (controle XAGUSD). Kosten 0,32/3650 × prijs per trade; geen swap (binnen de dag).
R = resultaat / ATR20 (dag, vorige dag). Splitsing: ontwikkeling 2003–14, validatie 2015–19, test 2020–24.
Geslaagd = gem R > 0 met t ≥ vereiste t (Bonferroni, research/teller.py) in ontwikkeling, én gem R > 0 in
validatie en test. Telt als 2 hypothesen.

E1 NFP-voortzetting: richting van de beweging 08:30 → 08:45 NY (koers bij de eerste M1 vanaf die tijden; geen
   handel als die beweging precies 0 is). Instap 08:45 in die richting, uit om 11:30 NY.
E2 CPI-voortzetting: zelfde regel op CPI-dagen.
Achtergrond: prijzen verwerken nieuws niet in één keer; voortzetting na macro-nieuws is beschreven voor valuta en
termijncontracten (o.a. Andersen e.a. 2003, 2007). Richting (voortzetting, niet omkeer) vooraf gekozen.
Fed-besluiten (FOMC) volgen in een latere ronde zodra een volledige officiële datumlijst 2003–2024 beschikbaar is.
