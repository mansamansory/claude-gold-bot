# Instructies voor Claude — CLAUDE GOLD BOT V1.0

Lees eerst **PROGRESS.md** (centraal projectgeheugen). Werk dat bestand bij na iedere betekenisvolle wijziging.

Vaste regels:
- Communiceer in het Nederlands. Eigenaar = projectmanager; Claude = ontwikkeling.
- EENVOUDIG • STABIEL • BETROUWBAAR. Eén architectuur: Python + MetaTrader5-package (Windows), SQLite, Telegram via stdlib.
- Volledig gescheiden van het ChatGPT-botproject: geen code of strategieën overnemen.
- Tijd: alles intern UTC via `core/timeutil.py` (enige tijdmodule). Geen hardcoded offsets. NL-tijd alleen voor presentatie.
- Risicobeheer gaat voor alles. Plafonds in `core/config.py` niet verhogen zonder expliciete toestemming. AUTO_LIVE blijft geblokkeerd.
- Nooit geheimen committen (`config/secrets.env` staat in .gitignore).
- Nooit verzonnen resultaten; onderscheid backtest / simulatie / demo / live. Claim geen uitvoering op de pc of telefoon van de eigenaar.
- Tests: `python -m unittest discover -s tests -t .` moeten slagen vóór elke commit.
- Statussen in rapportages: NIET GESTART / IN ONTWIKKELING / GETEST / GEVERIFIEERD / GEBLOKKEERD.
- Eigenaar wil na ELKE opdracht een voortgangsgrafiek per fase (afgevinkte opleverpunten van masterprompt §16, geen geschatte %), inclusief live-blokkade en de blokkade 'strategie met aangetoonde voorsprong'.
- Eigenaar wil dat Claude aangeeft wanneer een sterker AI-model (bijv. Claude Fable 5.2) zinvol is voor een taak, en wanneer een lichter model volstaat.
- Prioriteit (eigenaar 29-11): XAUUSD gaat altijd voor. BTC-EUR (alleen lezen, informatief) is een uitbreiding van het 'brein' en wordt alleen opgepakt als er geen XAUUSD-opdrachten zijn. BTC-signalen blijven gelabeld ONBEWEZEN tot een vooraf vastgelegd criterium is gehaald; regels wijzigen alleen met akkoord eigenaar.
- Werkwijze eigenaar 17-12-2026 (na extern advies): (1) een regel handelt pas als de profit factor na kosten ≥ 1,30 is
  t/m 2020 ÉN vanaf 2021; anders alleen meten. (2) Na een wijziging aan de handelsregels: 3 maanden of 100 trades niets
  meer aan die regels veranderen (alleen fouten en veiligheid), anders meet je niets. (3) Geen "verlies terugwinnen" als doel.
- Eigenaar 17-12-2026 20:36: "De AI is een arm, niet het lichaam van de bot." Op DEMO handelen alle poten (G1, W3, DAG, AI,
  AIB, AIDAG) om te oefenen en data te verzamelen; de PF ≥ 1,30-poort geldt voor echt geld. Uitschakelen van een poot op
  demo alleen met akkoord eigenaar.
- Eigenaar 21-12-2026 12:20: KANTOOR 3 = LIVE-account Fusion Markets, ALLEEN LEZEN. Geen enkele beslissing, order of
  wijziging vanuit engine, bot, AI of app. Alleen tools/kantoor3_lezer.py via core/alleen_lezen.AlleenLezen; de engine/AI
  lezen data/k3 niet. Dit pas wijzigen met expliciet akkoord van de eigenaar.
