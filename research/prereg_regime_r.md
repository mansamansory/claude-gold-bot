# Vooraf vastgelegd — REGIME_SWITCH_R_V1 (14-12-2026, vóór enige test)

Opdracht eigenaar 14-12-2026 08:36: "Wanneer we merken dat de markt van bearish naar bullish gaat dat de bot ook
bewust is van die switch en daarop gebaseerd posities opent." Besluit eigenaar: **direct op demo** (gelabeld
ONBEWEZEN, met leerlus en automatische rem). De backtest hieronder is informatief en bepaalt alleen of het label
ONBEWEZEN later mag vervallen; hij blokkeert de demo-inzet niet.

## Regime (H1, alleen afgeronde candles)
- EMA50 en EMA200 op de H1-slotkoers; ATR14 (H1, eenvoudig gemiddelde van de true range).
- BULL  = EMA50 > EMA200 én slot > EMA50.
- BEAR  = EMA50 < EMA200 én slot < EMA50.
- Anders: regime blijft wat het was (hysterese, voorkomt heen-en-weer).

## Instap (poot "R")
- Omslag BEAR → BULL bij het slot van een H1-candle → BUY bij de eerstvolgende M1 (ask).
- Omslag BULL → BEAR → SELL (bid).
- Geen instap als die H1-candle sluit tussen 16:00 en 18:00 NY (dagpauze), op vrijdag ≥ 12:00 NY, of in het weekend.
- Maximaal één R-positie tegelijk.

## Stop, doel, uitstap
- Stopafstand = min(1,5 × ATR14(H1), 0,6% van de prijs). De 0,6%-grens komt uit de minimale lotgrootte (0,01 lot
  past bij 0,25% risico op ±€10.000).
- Doel (TP) = 2 × stopafstand.
- Uitstap eerder bij: tegengestelde omslag (bij H1-slot), 48 uur na instap, of vrijdag 16:30 NY (geen weekend).

## Kosten (zoals alle eerdere rondes)
- Spread + commissie 0,32/3650 × prijs per trade; swap long −0,766, short +0,251 per 3650 per nacht
  (rollover di–za, woensdag 3×).

## Toets
- Data: Forex Tester M1 XAUUSD 2003–2026. Splitsing: ontwikkeling 2003–14, validatie 2015–19, test 2020–24,
  2025–26 alleen informatief. Uitkomst in R (resultaat / stopafstand).
- Geslaagd = gem R > 0 met t ≥ vereiste t (Bonferroni, research/teller.py) in ontwikkeling, én gem R > 0 in
  validatie en test. Telt als 1 nieuwe hypothese.

## Leerlus-varianten (schaduw, nooit orders; vooraf vastgelegd)
- R_basis        = live regel hierboven.
- R_doel_1R      = zelfde, doel 1 × stopafstand.
- R_met_D1       = alleen als de omslag dezelfde kant op wijst als D1 (slot > EMA50 D1 voor BUY, < voor SELL).
- Rem: laatste 12 R_basis-uitkomsten samen ≤ −6R, of 8 verliezen op rij → R automatisch op pauze (weer aan:
  /leren aan R). Voorstel tot overstap pas na ≥ 30 metingen, verschil ≥ 0,10R en t ≥ 2,0, en alleen met akkoord.

## Meerdere posities (besluit eigenaar 14-12-2026)
- max_open_positions 1 → 3 (expliciet akkoord eigenaar 08:36).
- Risico (expliciet akkoord eigenaar 14-12 08:39/08:41, alleen demo): 2% per trade, lotgrootte min 0,01 en
  max 0,12, daglimiet 6%, drawdown 15% (was 0,25% / 1% / 3%).
- Extra rem: gerealiseerd dagverlies + open risico (alle SL's) + nieuwe trade mag de daglimiet nooit
  overschrijden. Eén positie per poot (G1, W3, R). Stopafstanden (0,6%-grens) blijven zoals hierboven vastgelegd.
