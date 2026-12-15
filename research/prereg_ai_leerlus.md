# Pre-registratie — AI-leerlus (vastgelegd 14-12-2026, vóór de eerste meting)

**Hypothese:** de lokale AI (Ollama, qwen3:8b) met leerlus (schaduwscores, lessen, werkboek) doet uurvoorstellen
op XAUUSD die na kosten een positieve verwachting hebben.

**Meting (code: strategy/ai_learning.py):** elk uurvoorstel met geldige richting + stop/doel wordt op M15 nagerekend:
stop eerst = -1R (stop en doel in één candle → stop), doel = doel/stop, anders koers na 48 uur; kosten
0,32/3650 × prijs eraf. Alleen voorstellen met vertrouwen ≥ min_vertrouwen (0,6) tellen voor het criterium.

**Criterium "aangetoonde voorsprong":** ≥ 200 metingen, gemiddelde R > 0 en t ≥ vereiste t van de
hypothesenteller op het moment van toetsen (nu 3,57+). Zolang niet gehaald: ONBEWEZEN.

**Beperkingen (eerlijk):** metingen overlappen soms in de tijd (niet volledig onafhankelijk); het werkboek verandert
het model onderweg (meting per werkboekversie wordt apart bijgehouden); schaduwmetingen negeren slippage.
Ook bij een gehaald criterium beslist de eigenaar; live blijft geblokkeerd.

**Aanvulling 15-12-2026 (vóór er 200 metingen waren; n≈5):** de AI kijkt voortaan elke 15 minuten en direct na
een gesloten positie (besluit eigenaar). Kijkmomenten binnen hetzelfde uur overlappen sterk en zijn niet onafhankelijk.
Daarom telt voor het criterium uitsluitend het EERSTE kijkmoment van elk uur (aanleiding = 'uur'). De extra
kijkmomenten ('kwartier', 'na_sluiting') worden wel gemeten en gebruikt om te leren, maar niet voor het bewijs.
