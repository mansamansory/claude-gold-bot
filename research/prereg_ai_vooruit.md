# AI-trader vooruit-meting met sequentiële toets (VOORAF vastgelegd 16-12-2026, vóór de eerste meting)
Opdracht eigenaar 16-12 15:00 (punt 2: 'tussentijds stoppen'). Wat telt: alle GESLOTEN AI-posities (client_id CGB-AI-…)
die zijn GEOPEND vanaf 16-12-2026 13:29 UTC (start regelboek R1–R7). Uitkomst per trade in R = (uit − in)/(in − SL)
met teken van de richting (zoals core/evidence.bot_trades).
Regels wijzigen = nieuwe meting (nieuwe startdatum), anders telt het niet.

Toets: mixture-SPRT (always-valid; Johari e.a. 2017) op het gemiddelde R, H0: gemiddelde = 0.
σ = max(1,0; gemeten standaardafwijking), mengverdeling τ = 0,2 R, α = 0,05 (tweezijdig niet nodig: we toetsen beide
kanten via het altijd-geldige 95%-interval).
- BEWEZEN POSITIEF: Λ ≥ 20 én gemiddelde > 0 (= ondergrens altijd-geldig interval > 0).
- GEEN BRUIKBARE VOORSPRONG: bovengrens altijd-geldig interval < +0,10 R (±€2,50 per trade bij 0,01 lot) na ≥ 30 trades.
- Anders: LOOPT. Na elke gesloten trade opnieuw; mag op elk moment worden afgelezen zonder vals-positief-inflatie.
Ook als iets BEWEZEN POSITIEF wordt: eerst voorleggen aan de eigenaar en een onafhankelijke controle (sterker model).
