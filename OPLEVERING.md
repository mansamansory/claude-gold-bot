# OPLEVERING — CLAUDE GOLD BOT V1.0 als technisch platform (route 3)

Stand van zaken: 27-11-2026. Alle cijfers zijn reproduceerbaar; bronnen staan in PROGRESS.md en reports/.

## 1. Wat aantoonbaar werkt (GEVERIFIEERD op de echte pc en broker)

| Onderdeel | Bewijs |
|---|---|
| MT5-koppeling (Pepperstone demo 62160924) | verbindingstest 27-11 02:38 UTC; alleen de Pepperstone-terminal, login-check |
| Tijd (UTC intern, NY+7-brokerregel, NL in berichten) | gemeten offset +7200 s = regel; 2 jaar historie: 101/101 weekendopeningen 18:01 NY |
| Live analyse per minuut | 300 beslissingen op 27-11, geen gaten buiten geplande tests |
| Orderketen met broker-side SL/TP | testtrade ticket 103380148: geopend, geverifieerd, gesloten, geregistreerd |
| Risicobeheer | 0,25%/trade, 1 positie, daglimiet 1%, drawdown 3%, spread/marge/sessie, harde plafonds |
| Telegram-bediening | 13 commando's, autorisatie, briefings 07:30/21:30, wachtrij bij storing |
| Nieuwsfeed | kalender-blackout rond high-impact USD (actief); koppen-sentiment (observatie) |
| Stabiliteit | dubbele start, herstart-geheugen, MT5-uitval (10 s), internetuitval: allemaal geslaagd |
| Backtest-machine | 2 jaar M1, kosten + swap, chronologische split, geen look-ahead |
| Automatische start | map Opstarten, bot start MT5 zelf |
| Tests | 54+ unittests, alle geslaagd |

## 2. Wat (nog) NIET bewezen is

**Er is geen strategie met een aantoonbare voorsprong na kosten.** Er zijn vijf onafhankelijke aanpakken eerlijk getest:

| Aanpak | Uitkomst buiten de ontwikkeldata |
|---|---|
| EMA-trend-pullback | −17,8% over 2 jaar (kosten > voorsprong) |
| Smart Money Concepts (sweep + CHoCH + FVG) | PF 0,89 al in ontwikkeling, niet doorgezet |
| Aziatische range-breakout | PF 0,96 in ontwikkeling, niet doorgezet |
| Candlepatronen (12 patronen, goud/zilver/S&P) | 2 kandidaten, allebei negatief in de test |
| AI (gradient boosting, 25 features) | overfitting; walk-forward 18 mnd: +0,04 R/trade, t 0,3 |
| Methode eigenaar: H4-high/low-sweep met M15-bevestiging, SL 10,80 / TP 27 USD | mechanisch geen voorsprong (test −0,21 R); alleen Azië licht positief; zilver negatief |
| AI-filter op S1 (meta-labeling, 11 kenmerken, walk-forward 2019-2026) | filter iets beter maar niet significant; niet bevestigd op zilver |
| Methode VasilyTrader (EMA/SMA-cross, BOS, patroon-uitbraak, pullback+imbalance; H1 en H4, ronde 4) | geen haalt het criterium; werkt alleen in de goudhausse; pullback+imbalance op H4 zwak positief |
| Populaire YouTube/TradingView-strategieën: NY-ORB, Londen-sweep, vorige-dag-sweep (CRT), 4-uursrange-scalp, fix-short (ronde 3) | geen haalt het criterium; NY-ORB licht positief maar niet significant |
| Turn-of-month, goud/zilver-ratio, S1 op zilver (ronde 2) | geen voorsprong na kosten; januari-effect zwakke kandidaat (20 waarnemingen) |
| Martingale/bijkopen bij verlies (video TWP Robot, 4 varianten) | geen variant positief in de test; meer kleine winsten, af en toe een groot verlies |
| Video/TradingView-strategieën ronde 5 (VWAP+EMA, RSI-extreem, killzone-FVG, Londen-openingsuur, EMA 3/33) | geen haalt het criterium; Londen-openingsuur viel daarna af op 21 jaar nieuwe data (−0,054 R, t −2,83) |
| Ronde 6 op 23 jaar minuutdata (weekend-hold, Azië-long, VS-short, terugval, London-fix) | weekend-hold haalt het criterium → kandidaat voor observatie; de rest afgevallen |
| Trendvolgen meerdere dagen (Donchian 55/20, momentum 63d; 20 jaar D1) | alleen positief in de goudhausse 2022-26; ontwikkeling vlak/negatief, t < 2; swap (long ≈ 5%/jaar) eet het op; kopen-en-houden was beter |

Lopend onderzoek: route 1 (nieuwssentiment, eindmeting 14-12-2026).

## 3. Veiligheidsstatus

- Modus **SIGNAL_ONLY**: de bot plaatst geen orders.
- AUTO_DEMO alleen als MT5 meldt dat het account demo is. AUTO_LIVE is technisch geblokkeerd.
- Een strategie mag pas handelen na bewijs buiten de testdata én met toestemming van de eigenaar.
- Het Telegram-token en het demo-wachtwoord zijn op 28-11-2026 vervangen (eerder in de chat gedeeld).

## 4. Hoe je een nieuwe strategie toevoegt (voor een volgende sessie)

1. Maak een klasse in `strategy/` met `evaluate(m1, m5, m15, position_side) -> Signal` en registreer die in `strategy/factory.py`.
2. Leg de parameters **vooraf** vast in `config/settings.json`.
3. Test eerst alleen op de ontwikkelperiode: `python -m backtest.engine data/history_XAUUSD_M1.csv ontwikkeling`.
4. Is dat positief, dan één keer validatie en test. Alles wat er gebeurt, ook negatieve uitkomsten, komt in PROGRESS.md.
5. Daarna eerst live in SIGNAL_ONLY, dan AUTO_DEMO (eigenaar beslist), en nooit AUTO_LIVE in v1.0.

## 5. Bestanden

Code en documentatie staan op GitHub (mansamansory/claude-gold-bot) en in `C:\Claude-Gold-Bot`.
Dagelijks gebruik: HANDLEIDING.md. Projectgeheugen: PROGRESS.md. Regels voor Claude: CLAUDE.md.
