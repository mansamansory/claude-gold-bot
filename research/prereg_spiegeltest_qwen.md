# Spiegeltest Qwen (VOORAF vastgelegd 22-12-2026, voor de eerste vraag aan het model)
Akkoord eigenaar 22-12-2026 20:57: bouwen mag; STARTEN PAS als de lopende toetsen een uitslag hebben. Daarna de andere werkboeken.

Vraag: kijkt het model naar de markt, of kiest het altijd dezelfde kant?
Invoer: 60 vaste momenten (goud M1 Forex Tester 2020 t/m nov 2024, willekeurig gekozen, seed 40), invoer via de echte botcode
(build_snapshot, SYSTEM, werkboek, zelfde Ollama-aanroep). Elk moment 4x: markt echt/gespiegeld x geheugen huidig/leeg.
Spiegelen: elke koers p wordt 2 x huidige koers - p; historie BUY en SELL gewisseld. Geheugen = eigen resultaten, lessen, laatste
instappen; dat wordt NIET gespiegeld. Geen open posities, geen nieuwsagenda, geen dagpositie.
Maat: d = koop_score - verkoop_score. Klapt om = d heeft in de spiegel het tegengestelde teken (0 = niet omgeklapt).
Scheefheid = (d echt + d spiegel) / 2; onbevooroordeeld = 0, negatief = trekt naar verkopen.
Oordeel per geheugenstand:
- KIJKT NAAR DE MARKT: klapt om in >= 75% en |gemiddelde scheefheid| <= 0,05.
- KIEST VASTE KANT: klapt om in < 60%, of scheefheid met |t| >= 2,58 en |gemiddelde| > 0,05.
- anders TWIJFEL.
Minder dan 50 volledige momenten: ONVOLDOENDE.
Geheugen is (mede)oorzaak als |scheefheid| zonder geheugen minstens gehalveerd is en |t| van het gepaarde verschil >= 2,58.
De test meet richtinggevoel, GEEN winst. Per werkboek apart te draaien (--werkboek 1, 2, 3), zelfde momenten.

Startslot: (1) uitslag AI-evaluatie vastgelegd in research/data/ai_evaluatie_uitslag.json ({"klaar": true, ...});
(2) arena-kandidaten 21, 30 en 43 hebben een oordeel. Latere kandidaten tellen niet mee, anders komt er nooit een eind aan.
G1, W3, DAG en TL (100 trades) duren maanden tot jaren en raken Qwen niet: die houden de test niet tegen.
