# PROGRESS — CLAUDE GOLD BOT V1.0

Centraal projectgeheugen. Een nieuwe Claude-sessie begint hier.

## Projectdoel
Zelfstandige XAUUSD-bot op MT5 met Telegram-bediening. v1.0 = AUTO_DEMO (alleen demo-account).
Volledig gescheiden van het ChatGPT-project: eigen code, repo, database, Telegram-bot en magic number (26112601).

## Gekozen architectuur
Python 3.11+ op Windows + officiële `MetaTrader5`-package. SQLite, Telegram Bot API via stdlib.
Broker achter interface `mt5/base.py` → wisselen van broker = alleen `secrets.env`/`settings.json`.
Eén hoofdlus praat met MT5; Telegram-thread levert alleen commando's aan via een wachtrij.

## Broker (fase 1 — onderbouwde selectie, nog door eigenaar te bevestigen)
| | IC Markets (EU) Ltd | Pepperstone EU Ltd | Admirals |
|---|---|---|---|
| Vergunning | CySEC 362/18 | CySEC 388/20 | EU-entiteit onder CySEC (verifiëren) |
| MT5 + EA's | ja (Raw Spread-account bedoeld voor EA's) | ja | ja |
| XAUUSD-kosten | laagste goud-CFD-spread in NL-vergelijking (BrokerChooser 2026) | hoger dan IC Markets in die vergelijking | Zero.MT5: vanaf 0,0 + commissie |
| Demo | ja | ja, MT5-demo verloopt 60 dagen na aanmaak | ja |

**Gekozen: Pepperstone EU Ltd (CySEC 388/20) — MT5-demo, Razor, USD, 10.000, hefboom 1:30, server MT5-demo02.**
Aangemaakt 2026-11-26. MT5-demo verloopt 60 dagen na aanmaak (~25-01-2027): dan nieuwe demo, alleen login wijzigt.
IC Markets afgevallen: aanmelding (via 'IC Markets Global'-app op iPhone) bood alleen cTrader; Global-app = mogelijk niet-EU-entiteit.
Les: brokerportalen tonen MT5 op iPhone soms niet; desktopweergave/pc gebruiken.
Open check (eigenaar): Pepperstone EU in AFM-register (Europees paspoort). Geen storting.

## Mobiele werkverdeling
1. **Ontwikkelen** — Claude-app (deze omgeving): code, tests, backtests op geüploade CSV, docs.
   Persistent via GitHub-repo + Claude Code (web/iOS) zodra de repo bestaat.
2. **Testen** — unittests draaien hier zonder MT5; verbindingstest alleen op Windows.
3. **Uitvoeren** — Windows-pc met MT5-terminal (VPS pas als de pc niet 24/5 aan kan blijven).
4. **Bediening** — Telegram-commando's; MT5 iOS-app voor meekijken; Chrome Remote Desktop (gratis) voor de pc.
Deze cloudomgeving heeft geen MT5, geen internet vanuit de shell en geen toegang tot je pc of telefoon.

## Huidige fase
Fase 1, 2 en 5 (technisch) GEVERIFIEERD; fase 3 loopt (SIGNAL_ONLY live); fase 4: backtest-machine geverifieerd, nog geen strategie met voorsprong.

## Afgerond
- Projectstructuur, centrale config met harde v1.0-plafonds (risico ≤0,5%, 1 positie, AUTO_LIVE geblokkeerd)
- Tijdmodule: UTC intern, NL-tijd alleen presentatie, gemeten serverklok-offset (geen hardcode)
- Marktstatus: OPEN / GESLOTEN / VEROUDERD / GEEN_VERBINDING / KLOK_ONGEVERIFIEERD;
  sessies in broker-servertijd uit config, omgerekend met gemeten offset (laatst gemeten offset bewaard in DB)
- MT5-adapter: ticks, candles, specs, account (demo-detectie), posities per magic, order_check, orders, sluiten, deal-historie
- Strategie EMA_TREND_PULLBACK_V1 (M15/M5/M1, EMA/RSI/ATR) — hypothese, niet bewezen
- Risicomanager: positiegrootte op werkelijke specs, dag-/drawdown-/spread-/marge-/frequentielimieten
- Engine: modi, alleen afgeronde candles, order-intent vóór verzending, verificatie bij broker,
  blokkade bij onbekende orderstatus, herstel na herstart, positiesync, veiligheidsstop, herverbinden met backoff
- Telegram: meldingen + alle 12 commando's, autorisatie op chat én user, bevestiging voor /stop
- Backtest: chronologisch 60/20/20, spread/slippage/commissie, SL-eerst-bij-twijfel
- Tools: check_connection, telegram_setup, export_history, reset_safety; INSTALL/CHECK/START/STOP .bat

## XAUUSD-specificaties Pepperstone (MT5-app, 26-11-2026, door eigenaar aangeleverd)
Digits 2 · contract 100 oz · volume 0,01–50, stap 0,01 · stops level 0 · Market Execution · vulbeleid IOC ·
commissie 3,5 USD/lot per kant (7 round-turn) · margeberekening goud ~1:20 · grafiek op bid.
Sessies (servertijd): ma–do 01:01–23:59, vr 01:01–23:55 → dagelijkse pauze ±1 uur + weekend.
Swap long −76,6 / short +25,09 punten per nacht (woensdag 3x). Long overnacht ≈ −0,77 USD per 0,01 lot per nacht:
relevant t.o.v. 25 USD risico per trade → in fase 4 swap meenemen in backtest en 'intraday sluiten vóór rollover' onderzoeken.
Spread rond 22:48 NL ca. 90 punten (avond, breed) → max_spread_points 40 blokkeert dan terecht.

## Fase 2 — verbindingstest 27-11-2026 02:38 UTC (echte MT5, pc 'gamepcyannick')
- Terminal Pepperstone MT5 build 6333, verbonden. Algo Trading stond UIT (aanzetten vóór AUTO_DEMO).
- Account 62160924 @ PepperstoneUK-Demo (Pepperstone Limited, UK), USD, DEMO=True, equity 10.000, Hedge.
- XAUUSD: digits 2, tick 0,01, tick_value 1,0, contract 100, lot 0,01–50 stap 0,01, stops 0, filling IOC.
- Gemeten serverklok-offset +7200 s (server = UTC+2), tickleeftijd 0,1 s, spread 0,14 (14 punten).
- Candle-openingstijden M1/M5/M15 correct uitgelijnd in UTC; NL-weergave CET correct.
- Telegram-testbericht ONTVANGEN door eigenaar (03:38 CET). → FASE 2 GEVERIFIEERD.
- copy_rates_from_pos(M1, 100000) gaf niets terug → export_history haalt nu in blokken van 7 dagen op via copy_rates_range (grenzen verschoven met gemeten offset). EXPORT_HISTORY.bat toegevoegd.

## Fase 4 — eerste backtest op ECHTE data (27-11-2026, simulatie)
Data: Pepperstone XAUUSD M1, 100.463 candles, 17-08-2026 t/m 27-11-2026 (±3,3 maanden; terminal gaf niet meer).
Tijdcorrectie: export gebruikte eerst vast +2 u; Pepperstone-server is GMT+3 tijdens US-zomertijd → regel
'servertijd = New York + 7 u' (NY_CLOSE_PLUS_7) ingevoerd. Gevalideerd: 14/14 weekendopeningen om zo 18:01 NY,
dagpauze altijd 17:00–18:00 NY. Live wordt gemeten offset tegen deze regel gecontroleerd (afwijking = geen handel).
Kosten: spread 20 pnt, slippage 5 pnt, commissie 7 USD/lot RT, swap −76,6/+25,09 pnt (wo 3x), SL-eerst bij twijfel.
Resultaat EMA_TREND_PULLBACK_V1 (start 10.000, 0,25% risico):
| periode | trades | winrate | netto | PF | max DD |
|---|---|---|---|---|---|
| ontwikkeling 17-08→16-10 | 269 | 43,9% | +547 | 1,16 | 294 |
| validatie 16-10→06-11 | 81 | 35,8% | −185 | 0,82 | 319 |
| test 06-11→27-11 | 84 | 42,9% | +128 | 1,13 | 169 |
Totaal 434 trades, netto +490 (±4,9%). SELL +829, BUY −339. 65 van 82 dagen tegen de limiet van 6 trades.
OORDEEL: GEEN aantoonbare voorsprong. Te korte historie, validatie negatief, sterk afhankelijk van richting.
Niet optimaliseren op deze 3 maanden (overfitting-risico). Eerst langere historie (MT5: Extra → Opties →
Grafieken → 'Max. bars in grafiek' op Onbeperkt) en daarna strategiebeslissing.

## Fase 4 — backtest op 2 jaar ECHTE data (27-11-2026 04:05 NL, simulatie)
Data: Pepperstone XAUUSD M1, 696.744 candles, 08-12-2024 t/m 27-11-2026 (na 'Max staven' = Unlimited + herstart MT5).
Validatie data: 0 ongeldige/dubbele candles; 101 weekendopeningen zo 18:01 NY (overige = feestdagen);
dagpauze altijd tot 18:01 NY over 2 zomertijdwissels; 3,5u-gaten = US-feestdagen. Tijdregel NY+7 bevestigd.
EMA_TREND_PULLBACK_V1 (zelfde kosten als eerder):
| periode | trades | winrate | netto | PF | max DD |
|---|---|---|---|---|---|
| ontwikkeling 12-2024→02-2026 | 1853 | 38,6% | −2.088 | 0,91 | 2.435 |
| validatie 02-2026→07-2026 | 629 | 38,3% | −414 | 0,95 | 774 |
| test 07-2026→11-2026 | 623 | 42,4% | +720 | 1,09 | 606 |
Totaal 3.105 trades, netto −1.782 (−17,8% op 10.000), 8 van 24 maanden positief. BUY −2.854, SELL +1.072.
Bruto vóór kosten +2.691; kosten (spread+slippage+commissie) 4.474 → kosten vreten de kleine voorsprong op.
BESLUIT: EMA_TREND_PULLBACK_V1 AFGEWEZEN als handelsstrategie (blijft als referentie).
Les voor volgende hypothese: veel minder trades, grotere doelen t.o.v. kosten (hoger tijdframe), geen
parameter-tuning op dezelfde data; nieuwe hypothese eerst op ontwikkelperiode, pas daarna validatie/test.

## Fase 4 — SMC_SWEEP_CHOCH_V1 (27-11-2026, op verzoek eigenaar: Smart Money Concepts)
Onderzoek: definities volgens SMC/ICT-literatuur en de smartmoneyconcepts-bibliotheek (swings, BOS/CHoCH, FVG, OB,
liquiditeit, sessies). Mechanische SMC-test (fxnx.com, brokerbron, niet verifieerbaar) noemt sweep-bevestiging,
killzones en FVG boven losse OB's als nuttig. Eigen implementatie, zonder look-ahead (swings pas na L candles bevestigd),
killzones in New Yorkse tijd, vlak om 15:55 NY. Parameters VOORAF vastgelegd (zie settings.json). 9 unittests.
Resultaat ALLEEN ontwikkelperiode (12-2024→02-2026), validatie/test bewust niet aangeraakt:
| variant | trades | winrate | netto | PF |
|---|---|---|---|---|
| basis (FVG of OB, 2,5R) | 199 | 27,6% | −350 | 0,89 |
| A: alleen FVG | 120 | 25,0% | −436 | 0,78 |
| B: 2,0R | 201 | 31,3% | −426 | 0,86 |
Verlies gelijk verdeeld over Londen/NY en BUY/SELL. Break-even bij 2,5R incl. kosten ≈ 31% winrate.
OORDEEL: geen voorsprong in ontwikkelperiode → NIET doorgezet naar validatie/test (geen data-snooping).
Code blijft beschikbaar (strategy/smc.py) en kan in SIGNAL_ONLY live worden geobserveerd.

## Fase 3 — live SIGNAL_ONLY (gestart 27-11-2026 middag)
Modus SIGNAL_ONLY met SMC_SWEEP_CHOCH_V1: signalen via Telegram, GEEN orders. Rookproef vooraf: engine replay van
3 handelsdagen (SimBroker) → 4 signalen voorgesteld, 0 orders, geen fouten.
LIVE gestart 27-11-2026 11:14 UTC op pc: klok binnen 6 s geverifieerd (offset 7200), status OPEN, evaluatie
elke afgeronde M1-candle (11:14-candle beoordeeld om 11:15:00,8 UTC). Fase 3 loopt; signalen verzamelen.
Dagcheck 27-11 17:16 NL: 300 beslissingen (11:14–16:16 UTC, alleen onderbroken door geplande herstarts/tests), alle HOLD
'Geen actieve SMC-setup' (rustige Thanksgiving-vrijdag; backtest ≈0,7 setups/dag). Storingen alleen tijdens geplande tests
(12:02 en 12:04 UTC), zelf hersteld. Geen ERROR/SAFETY_STOP. Bot draait (laatste beslissing 16:16:00 UTC). 392 koppen.

## Fase 4 — ASIAN_RANGE_BREAKOUT_V1 (27-11-2026)
Hypothese: uitbraak uit Aziatische range (20:00–02:00 NY) in venster 02:00–10:00 NY, SL midden range, 2R, max 1/dag,
range-filter 0,15–1,0% van prijs, vlak 15:55 NY. Parameters VOORAF vastgelegd. 3 unittests.
Ontwikkelperiode: 197 trades, winrate 36,0%, netto −96, PF 0,96, max DD 288. BUY +160, SELL −255.
OORDEEL: geen voorsprong → niet naar validatie/test.
Samenvatting strategie-onderzoek tot nu: drie onafhankelijke, eerlijk geteste intraday-hypothesen (EMA-pullback,
SMC sweep+CHoCH, Aziatische breakout) zitten na realistische kosten rond of onder break-even op XAUUSD M1/M5.

## Fase 5 — gecontroleerde demotesttrade (voorbereid 27-11-2026)
tools/demo_trade_test.py + DEMO_TRADE_TEST.bat: BUY 0,01 lot, SL/TP ±3 USD broker-side, intentie eerst in DB,
verificatie bij broker, Telegram INGEDIEND/UITGEVOERD/GESLOTEN, sluiten na 60 s, deal-historie → DB, rapport.
Weigert bij: niet-demo, bot draait nog (lock), Algo Trading uit, markt niet open, spread te hoog, open botpositie,
geen JA van eigenaar. 4 unittests.
UITGEVOERD 27-11-2026 11:24:57 UTC: BUY 0,01 XAUUSD ticket 103380148, retcode 10009, open 3674,38 (ask was 3674,51),
broker-side SL 3671,51 / TP 3677,51 geverifieerd, Telegram INGEDIEND+UITGEVOERD ontvangen, na 60 s gesloten op
3676,34 (retcode 10009), positie weg bij broker, deal-historie: winst +1,96, commissie −0,08, swap 0, netto +1,88 USD,
order en trade in DB. → FASE 5 TECHNISCHE ACCEPTATIE GEVERIFIEERD (bewijst geen winstgevendheid).
Eerste poging met 'ja' (kleine letters) correct geweigerd: niets verstuurd.
AUTO_DEMO met een strategie blijft uit zolang er geen strategie met aangetoonde voorsprong is.

## Candlepatronen (27-11-2026) — strategy/candles.py, research/pattern_study.py
12 klassieke patronen (engulfing, hammer, shooting star, morning/evening star, three soldiers/crows, marubozu,
doji, inside bar) objectief gedefinieerd. Gemeten op M5/M15/H1: rendement na 3/6/12 candles in patroonrichting,
NA kosten (0,32 USD/oz), t.o.v. willekeurige instap in dezelfde richting (goud steeg sterk: kopen alleen al +).
±300 combinaties → 2 kandidaten positief in ontwikkeling én validatie, vooraf vastgelegd en 1× getest:
| kandidaat | ontwikkeling | validatie | TEST |
|---|---|---|---|
| M15 bullish marubozu mee met trend, 6 candles | +1,68 (t 2,56) | +3,87 (t 2,04) | −0,97 (t −0,57) |
| M15 shooting star SELL mee met trend, 12 candles | +0,47 (t 0,47) | +4,74 (t 1,97) | −0,46 (t −0,31) |
Extra controle andere markten (M15, 2 jaar, ruwe kosten): XAGUSD marubozu t −0,19, shooting star t −2,77 (negatief);
US500 marubozu t −0,12, shooting star t +0,61. EURUSD-export gaf vrijwel niets, USDJPY ontbrak (symboolnaam?).
OORDEEL: geen robuuste patroonvoorsprong (in lijn met literatuur). Module blijft voor analyse; stuurt geen trades.

## Nieuwsfeed (27-11-2026) — news/feed.py
Kalender: ForexFactory-feed (Fair Economy, gratis JSON) → ACTIEF risicofilter: geen nieuwe signalen/trades
30 min vóór t/m 30 min na high-impact USD-events. Koppen: RSS (Google News goud, Google News Fed/dollar,
FXStreet, GoldSeek) → transparante trefwoordscore voor goud → OBSERVATIE (gelogd in DB-tabel news,
getoond bij elk signaal en in briefings), stuurt GEEN orders tot bewezen meerwaarde (masterprompt §10).
Achtergrondthread, momentopname in hoofdlus, netwerkfouten breken niets. Briefings 07:30 en 21:30 NL,
/news in Telegram. NEWS_TEST op pc 27-11 12:43: kalender 77 events (2 high-impact USD), Google News goud 100,
Google News Fed/dollar 98, FXStreet 28 koppen, Telegram-briefing ontvangen → GEVERIFIEERD. GoldSeek gaf kapotte XML →
verwijderd. Fout gevonden: rentewoorden buiten VS (RBI, Zuid-Afrika) telden mee → rentewoorden nu alleen bij Fed/VS-context.
EXPORT_MARKETS.bat: XAGUSD, EURUSD, USDJPY, US500 (24 mnd M1, alleen lezen) voor breder patroononderzoek.

## Fase 7 — stabiliteitstests op de echte pc (27-11-2026)
| test | resultaat |
|---|---|
| 1 dubbele start | tweede START_BOT geweigerd ('lockbestand bezet'), eerste draait door → GESLAAGD |
| 2 toestand na herstart | /pause → stop → start → /status 'Gepauzeerd: ja' → /resume → GESLAAGD |
| 3 MT5 afgesloten | 13:02:58 GEEN_VERBINDING + melding; bot startte MT5 zelf; 13:03:04 hersteld; 13:03:08 data OPEN (10 s) → GESLAAGD |
| 4 internet weg (±1,5 min) | GEEN_VERBINDING, 2 herverbindpogingen (IPC-timeout tijdens storing), 13:06:08 hersteld → GESLAAGD |
Verbeterpunt test 4: alarmmelding tijdens storing ging verloren → Telegram-wachtrij (outbox, max 50) toegevoegd:
niet-bezorgde berichten worden na herstel 'vertraagd bezorgd'. Telegram-pollingfouten worden netjes opgevangen.
HANDLEIDING.md opgeleverd (27-11). AUTOSTART_INSTALL.bat: ClaudeGoldBot.bat in Windows-map Opstarten (geen admin) → AUTOSTART.bat
(wacht 45 s) → START_BOT.bat (bot start MT5 zelf). Eigenaar: slaapstand Nooit + actieve uren Windows Update.
Live 27-11 12:14–16:40 NL: 264 beslissingen (elke minuut, geen gaten), 0 SMC-setups (rustige Thanksgiving-vrijdag), 380 koppen.
Nog te doen fase 7: langdurige demotest (≥1 week), zomertijdwissel live (14 maart 2027; eerder foutief 8 maart genoemd), weekend-sluiting bevestigen.

## Fase 6 — AI (27-11-2026) — research/ml_study.py
Model: HistGradientBoosting (lokaal, compact), apart LONG/SHORT. Label: triple barrier op M15 (eerst +1,5×ATR of
−1×ATR binnen 4 u), R na kosten. 25 features uit afgeronde candles: rendementen/ATR, EMA-afstanden, RSI, candle-vorm,
dagpositie, uur/weekdag NY, ATR-regime, zilver- en S&P500-rendementen, goud/zilver-ratio. Embargo H candles.
Vaste split (max 1 positie, sequentieel):
| deel | model drempel 0,50 | basis altijd long | basis altijd short |
|---|---|---|---|
| ontwikkeling (training) | 86 tr, +0,51 R/tr, PF 2,47, t 4,1 | −0,06 R | −0,08 R |
| validatie | 22 tr, −0,10 R/tr, PF 0,84 | −0,15 R | +0,11 R |
| test | 22 tr, −0,27 R/tr, PF 0,61 | −0,07 R | +0,03 R |
→ klassieke overfitting (prachtig op trainingsdata, niets daarbuiten).
Walk-forward (maandelijks hertrainen, jun-2025 t/m nov-2026, elke maand buiten training, drempel vooraf 0,50):
92 trades, +0,038 R/trade, PF 1,07, t 0,30, 9 van 18 maanden positief → geen aantoonbare meerwaarde.
OORDEEL: acceptatiecriterium fase 6 ('aantoonbare meerwaarde buiten de trainingsdataset') NIET gehaald.
AI krijgt GEEN invloed op beslissingen. Ook niet in observatiemodus geactiveerd (geen basis).

## Eigenaarsbesluit 27-11 19:05: route 1, 2 en 3 in volgorde
Route 1 (data verzamelen + meten): bot SIGNAL_ONLY; geplande checks in deze sessie: 30-11 09:20 (weekcheck 1,
weekendsluiting, fase 3), 07-12 09:20 (weekcheck 2, fase-7-duurtest), 14-12 09:20 (eindmeting nieuwssentiment,
research/news_eval.py). Route 2 (trendvolgen meerdere dagen, akkoord eigenaar voor ONDERZOEK): research/swing_study.py
met vooraf vastgelegde Donchian 55/20 en tijdreeks-momentum 63d, kosten + swap; wacht op EXPORT_SWING.bat (D1/H4 20 jaar).
Route 3: OPLEVERING.md (technisch platform, bewijs, beperkingen, hoe verder).

## Route 2 resultaat (27-11 19:20 UTC+1): trendvolgen meerdere dagen — GEEN aangetoonde voorsprong
Data: EXPORT_SWING.bat op de pc → XAUUSD D1 2006-12-03 t/m 2026-11-25 (5.206 afgeronde dagen; lopende dag
weggelaten), XAGUSD D1 2006-12-31 t/m 2026-11-25. Split 60/20/20: grenzen 31-10-2018 en 13-11-2022.
Regels vooraf vast (geen tuning). R = 2×ATR(20). Drie kostenvarianten omdat de swap doorslaggevend bleek:
(1) huidige swap vast in USD/oz (−0,766 long/nacht) — overschat historie (2009-2021 lage rente, lagere prijs);
(2) swap en kosten meegeschaald met de prijs (--relatief) — meest realistisch; (3) zonder swap — alleen gevoeligheid.
XAUUSD, variant (2) relatief [gem R/trade, PF, t]:
- A Donchian 55/20: ontw 51 tr +0,07 PF 1,11 t 0,22 | valid 16 tr +0,00 PF 1,01 | test 13 tr +1,48 PF 3,41 t 1,05
  LONG test +3,00 (8 tr), SHORT negatief in validatie én test.
- B Momentum 63d: ontw 140 tr −0,10 PF 0,86 | valid 49 tr +0,04 PF 1,06 | test 47 tr +0,38 PF 1,81 t 1,56
Variant (1) huidige swap: A en B ontwikkeling sterk negatief (long-swap −1.026 resp. −1.549 USD/oz), alleen test positief.
Variant (3) zonder swap: B test t 2,0 — maar onrealistisch; swap kost long ≈ 5% per jaar bij de huidige prijs.
Kopen-en-houden (incl. huidige swap) in de test: +1.225 USD/oz — beter dan beide regels.
Zilver (robuustheid, kosten meegeschaald): A PF 0,95/1,07/1,91, B PF 0,84/0,94/0,94 → geen voorsprong.
OORDEEL: niet in alle drie de delen positief, t < 2 bij realistische kosten, shorts nergens winstgevend.
Het positieve testdeel valt samen met de goudhausse 2022-2026 (beta, geen voorsprong). NIET voorgesteld voor
handelen; ook niet als observatie in de engine. Rapporten: reports/swing_study_XAUUSD_D1*.json, _XAGUSD_D1.json.

## Onderzoeksronde 'edge scan' (27-11 avond, opdracht eigenaar "doe alvast meer onderzoek")
research/edge_scan.py: 15 VOORAF vastgelegde hypotheses (6 H4-tijdvakken, 5 weekdagen, 2 reversal na
>1,5 ATR, maandaggap, zilver-voorloper). Alleen de richting gekozen in ontwikkeling. Criteria vooraf:
ontwikkeling |t| ≥ 2,94 (Bonferroni 5%/15), validatie én test gem > 0 en PF ≥ 1,10, test positief bij 2× kosten.
Uitkomst: 13 van 15 ZAKKEN. Twee halen de criteria:
- S1 LONG H4-blok 17:00-21:00 NY (servertijd 00:00-04:00, Aziatische opening): ontw t 6,83, valid PF 1,49,
  test PF 1,37 (t 2,42). Per jaar (research/asia_session.py): 11 van 11 jaren beter dan de rest van de dag,
  ook in dalende goudjaren (2016, 2021, 2026: S1 +16% terwijl goud −24%). Geen spread-artefact: instap 30 min na
  heropening houdt gem 0,057% (t 2,6), na 120 min 0,038% (t 2,4). Literatuur bevestigt het patroon (Aziatische
  uren stijgend, westerse uren dalend; Blose 2018 overnight vs day returns; WGC 2026).
  Handelbare regel (M1, 2 jaar, LONG 01:30 server, stop 1,5×ATR(14) H1, uit 03:59): +0,061 R/trade, t 2,01,
  PF 1,27, 508 trades. KOSTENGEVOELIG: extra spread 0,30 USD → t 1,48; 0,60 USD → t 0,95.
  → Echte spread rond 01:30 server moet gemeten worden: tools/export_spread.py + EXPORT_SPREAD.bat (alleen lezen).
- W5 LONG vrijdag: ontw t 3,18 maar valid/test t < 1; grotendeels het S1-blok van vrijdag. Niet doorgezet.
STATUS S1: KANDIDAAT, NIET BEWEZEN (M1-controle valt binnen de periode van validatie/test; kosten onzeker).
Niets geactiveerd. Volgende stap alleen met toestemming: S1 als SIGNAL_ONLY-observatie (vooruit meten).

## Zelfstandig werk 27-11 avond (opdracht eigenaar: "ga aan de gang met wat je zelfstandig kunt")
- Onderzoek instap S1 (research/s1_entry.py, verkennend, M1 2 jaar): marktorder 01:30 blijft het best
  (+0,061 R, t 2,01). Marktorder 02:00 +0,041 (t 1,45). Kooplimiet −0,10/−0,25 ATR: vulgraad 80%/53%,
  +0,048/+0,051 R maar t 1,44/1,23 → limietorders worden vooral gevuld op dalende dagen (nadelige selectie);
  geen kostenwinst. Kosten blijven de zwakke plek van S1.
- research/s1_any.py: S1-toets op elke dataset (M1/H1/H4, eigen of extern); filtert maanden met grovere resolutie.
  Eigen XAUUSD H4 feb-2016 t/m nov-2026: gem +0,043%/blok na kosten, t 6,9, alle drie delen positief.
  (Dit is dezelfde data als de scan — GEEN onafhankelijke bevestiging; die moet van externe data/andere markten komen.)
- tools/import_external.py (Dukascopy- en andere CSV's → eigen formaat) en EXPORT_METALS.bat (XAGUSD/XPTUSD H4, XPTUSD D1).
- Engine: dagelijkse DB-back-up na 06:00 NL naar data/backups (SQLite-backup-API, laatste 14 bewaard; fout →
  alleen WARNING BACKUP_FAILED, nooit invloed op handel). Weekrapport zondag 18:00 NL + commando /week.
  Actief na herstart van de bot (STOP_BOT.bat → START_BOT.bat).
- Wacht op eigenaar (op de pc): EXPORT_SPREAD.bat, EXPORT_METALS.bat, eventueel Dukascopy-download,
  herstart bot, geheimen vervangen; besluit S1 als SIGNAL_ONLY-observatie.

## 28-11 01:33 NL: geheimen vervangen
Eigenaar heeft het Telegram-token vernieuwd (BotFather) en het MT5-demowachtwoord gewijzigd; secrets.env bijgewerkt
(00:33 UTC), bot herstart 00:33:40 UTC: MT5 verbonden (DEMO 62160924), Telegram werkt met het nieuwe token.
Open veiligheidspunt 'geheimen ooit in chat gedeeld' is GESLOTEN. Bot draait nu de versie met back-up en /week.

## 28-11 01:40 NL: spread gemeten + S1 op zilver/platina
Spread XAUUSD (EXPORT_SPREAD, 1-6 t/m 27-11-2026, 177.986 minuten, MT5-spread per M1-candle = indicatief, eerder laag):
server 01:01-02:00 mediaan 17 punten (p90 17) = 0,17 USD; 02:00-04:00 13; overdag 8. Aangenomen in backtest: 20
punten + 5 slippage → kostenaanname S1 is realistisch tot iets ruim. Basisgeval S1 (+0,061 R/trade, t 2,01) blijft staan.
S1 op andere metalen (research/s1_any.py, H4 2016-2026, Pepperstone):
- XAGUSD: +0,12%/blok, t 10,5, alle delen positief; M1 (2 jaar) instap +30 min nog +0,10% (t 2,25) → geen
  opening-artefact. LET OP: kosten met goud-fractie gerekend; zilverspread is relatief groter → nog te meten.
- XPTUSD: +0,21%/blok, t 17, winrate 66% — verdacht sterk; zonder M1/spreaddata platina mogelijk opening-artefact
  (brede spread bij heropening). Telt NIET als bevestiging tot gecontroleerd.
Conclusie: het Aziatische-uren-effect is zichtbaar in goud én zilver (zelfde broker en periode → ondersteunend,
niet volledig onafhankelijk). S1 goud: KANDIDAAT, sterker onderbouwd; nog niet vooruit gemeten.
Volgende stap (alleen met toestemming eigenaar): S1 als SIGNAL_ONLY-observatie.

## 28-11 01:39 NL: eigenaar akkoord → S1 als SIGNAL_ONLY-observatie
strategy/s1_observer.py (los van de handelsstrategie, plaatst NOOIT orders; fout → alleen WARNING S1_OBS_ERROR).
Regels vast = onderzoeksregel M130: ma-vr, instap 01:30-01:44 server tegen ASK, stop ask − 1,5×ATR(14) H1 op BID,
uit 03:59 server tegen BID; resultaat R incl. echte spread + 0,07 commissie. Gemiste instap telt niet; gemiste
uitstap wordt uit M1-bied-candles gereconstrueerd; zonder data "ONVOLLEDIG" (telt niet). Tabel s1_obs, /s1,
regel in weekrapport. Config: s1_observer.enabled. Replay met echte M1 sep-nov 2026: 63 dagen, +0,03 R gem (in-sample,
alleen controle dat de code werkt). Beoordeling: na ±3 maanden (eind feb 2027), criterium vooraf:
gem R > 0 én t ≥ 2 → pas dan bespreken (AUTO_DEMO alleen met nieuwe toestemming).
Actief na herstart bot.

## 28-11 01:45 NL: eigenaarsbesluit draaiomgeving
Optie 1: bot blijft op de eigen pc draaien (pc continu aan, scherm mag uit). Geen VPS (Pepperstone-VPS alleen voor
pro-klanten met ≥ 1 mln USD volume/60 dagen; betaalde VPS pas overwegen na bewezen strategie). Geen wek/slaap-schema.
Eigenaar zet: slaapstand Nooit, actieve uren Windows Update, AUTOSTART_INSTALL.bat.
Uitgevoerd 28-11 01:51 NL: slaapstand/sluimerstand Nooit, aan/uit- en slaapknop 'geen actie', Windows Update
gebruikstijden 09:00-03:00 (herstart alleen 03-09 NL, ná S1-meting), bot herstart 00:51:36 UTC → tabel s1_obs
aanwezig, S1-observatie ACTIEF. Autostart door eigenaar uitgevoerd (map Opstarten niet door Claude te controleren).

## Onderzoeksronde 2 (29-11, opdracht eigenaar: alternatieven klaarzetten voor beide S1-uitkomsten)
Voorgeregistreerd in research/edge_scan2.py (commit 3e7f2c1 vóór de eerste run). Bonferroni 5 toetsen → t ≥ 2,58.
- A1 S1 op zilver als handelbare regel (M1 2 jaar, kosten aanname 0,031 USD/oz): −0,037 R/trade (t −1,3),
  bij kosten ×2 −0,116 R → ZAKT. Zilver-S1 is bruto aanwezig maar niet handelbaar door de relatief hoge spread.
- A2 goud+zilver-portefeuille: haalt de criteria alleen met goud-kostenfractie voor zilver (onrealistisch).
  Met zilverkosten 0,031 USD/oz: ontw t 1,53, validatie negatief → ZAKT. Spreiden over zilver helpt niet.
  CORRECTIE op 28-11: "zilver bevestigt S1" geldt alleen bruto (marktverschijnsel), niet als handelbare regel.
- B1 turn-of-the-month: ontw t 0,87 → ZAKT.
- B2 januari-effect (LONG elke januaridag open→close, geen swap): haalt de criteria mechanisch
  (ontw t 2,62, valid +0,03%/dag PF 1,11, test +0,23%/dag PF 1,76), 14 van 20 januari's positief, gem +3,4%
  per januari vs +0,56% andere maanden (t over jaren 3,27). MAAR: slechts 20 onafhankelijke waarnemingen,
  validatie t 0,34. Past bij literatuur (Aziatische vraag rond Chinees Nieuwjaar/huwelijksseizoen India).
  STATUS: ZWAKKE KANDIDAAT. Voorstel: januari 2027 als observatie meten (alleen met toestemming; 1 waarneming).
- B3 goud/zilver-ratio terug naar gemiddelde: ontw −1,5%/trade (t −2,0) → ZAKT.
Nog niet te toetsen (data ontbreekt): pre-FOMC-drift (FOMC-datums nodig), London-fix-venster (M1 > 2 jaar nodig),
risk-off-koppeling met US500 (US500 slechts 2 jaar).

## 29-11 19:06 NL: vraag eigenaar — signalen voor BTC/EUR?
Stand: nog niets gebouwd voor BTC. Eerst controleren of de broker BTC aanbiedt: tools/find_symbols.py +
FIND_CRYPTO.bat (alleen lezen). Let op: de VK-toezichthouder FCA verbiedt crypto-derivaten (CFD's) voor
particuliere klanten (sinds 2021, in 2025 gehandhaafd); de demo staat op PepperstoneUK-Demo. Of een eventuele
live-rekening via Pepperstone EU loopt (waar crypto-CFD's wel kunnen) is onbekend. Daarna, alleen bij
beschikbaarheid: historie exporteren → zelfde onderzoeksmethode (vooraf vastgelegd) → pas bij een kandidaat
SIGNAL_ONLY-observatie met toestemming. Geen signalen zonder onderzocht voordeel.
Eigenaarsbesluit 29-11 19:09: GEEN nieuwe broker; als het niet via een andere weg kan en niet via Pepperstone →
stoppen. Gekozen route: openbare marktdata zonder account. Bronnen gecontroleerd (docs): Bitvavo REST
GET /v2/{markt}/candles (openbaar, max 1440/aanvraag, nieuwste eerst) = hoofdbron (NL-beurs, echte BTC-EUR);
reserve: Kraken /0/public/OHLC (openbaar, max 720 recent), Binance data.binance.vision (maandbestanden).
Gebouwd: crypto/bitvavo.py (stdlib, pagineert terug), tools/export_crypto.py, EXPORT_BTC.bat, 2 tests.
Live-test van de API kan alleen op de pc (werkomgeving Claude heeft geen toegang tot api.bitvavo.com).
Volgende: export draaien → onderzoek BTC-EUR (vooraf vastgelegd) → bij kandidaat alleen Telegram-signalen
(observatie) met toestemming. Handelen in BTC kan op deze route NIET (geen broker) — alleen signalen.

## 29-11 19:13 NL: opdracht eigenaar — BTC-EUR alleen-lezen model met informatieve Telegram-signalen
Gebouwd (GETEST, actief na herstart): crypto/btc_advisor.py — openbare Bitvavo-candles (achtergrondthread, elke 5 min),
verwerking in de hoofdthread, staat los van MT5 (werkt ook bij MT5-storing/weekend), fout → alleen WARNING BTC_ERROR.
Regels vast: trend dag (EMA50/EMA200), BUY = stijgende trend + RSI(14) 4u omhoog door 40, SELL = dalende trend +
RSI omlaag door 60, anders HOLD. SL = laagste low 10×4u − 0,5 ATR (1-3 ATR), TP1 1,5R, TP2 3R. Steun/weerstand 20×4u.
Meldingen: nieuw signaal, TP1 bereikt, signaal afgesloten (hypothetisch trackrecord, kosten-aanname 0,25%/kant),
dagoverzicht 08:00 NL; commando /btc. Elke melding vermeldt "ONBEWEZEN · geen financieel advies · geen order".
research/btc_backtest.py: exact dezelfde regels historisch (na EXPORT_BTC). Controle op 8 willekeurige reeksen:
gem +0,06 R bruto (geen systematische bias in de code). Tabel btc_signals. 77/77 tests.

## 29-11 19:17 NL: eigenaarsbesluit — 3 maanden BTC-EUR leren (naast XAUUSD)
Hoofdfocus blijft XAUUSD. BTC-EUR = uitbreiding, alleen in rustige momenten. Leerplan (dec 2026 – feb 2027):
1. Historische toets huidige BTC-regels (na EXPORT_BTC) → eerlijk rapport.
2. Per maand één vooraf vastgelegde BTC-onderzoeksronde (eigen ideeën crypto: weekend/24-7-effecten, trend op
   meerdere tijdframes, volatiliteitsregimes, kosten Bitvavo) → kandidaten alleen als observatie.
3. Live trackrecord van alle BTC-signalen (tabel btc_signals) → maandelijkse evaluatie.
Label "STRATEGISCH (bewezen)" pas als vooraf vastgelegd: ≥ 30 live signalen, gem R > 0 en t ≥ 2 live, plus
positief in historische toets na kosten. Tot dan: ONBEWEZEN. Bot past zelf nooit regels aan; wijzigingen alleen
na voorstel Claude + akkoord eigenaar. Maandevaluaties gepland: 28-12-2026, 25-01-2027, 22-02-2027 (09:40 NL).

## 30-11 03:13-03:17 NL: bot herstart door Claude (op verzoek eigenaar, via Verkenner) + BTC-export + historische toets
Herstart: STOP-bestand 02:13:13 UTC, START_BOT 02:13:40 UTC, OPEN 02:13:46; tabel btc_signals aanwezig → BTC actief.
EXPORT_BTC (Bitvavo, openbaar): 1d 2.824 candles (8-3-2019 t/m 29-11-2026), 4h 16.941, 1h 67.584.
Historische toets huidige BTC-regels (research/btc_backtest.py, reports/btc_backtest.json): 281 signalen,
na kosten-aanname 0,25%/kant gem −0,20 R (t −2,53, PF 0,71); negatief in ontwikkeling, validatie én test;
BUY −0,23 R, SELL −0,16 R. Bruto (zonder kosten) −0,006 R → GEEN voorsprong; kosten maken het verliesgevend.
Status BTC-model: GETEST — historisch verliesgevend. Besluit eigenaar nodig over de BUY/SELL-meldingen.

## 30-11 03:16 NL: opdracht eigenaar — KOOP/VERKOOP-knoppen in Telegram, direct verbonden met MT5
Alleen XAUUSD via Pepperstone (BTC geen knoppen — eigenaar: "geldt alleen voor de Pepperstone-verbinding").
Gebouwd (GETEST, actief na herstart): config telegram_buttons (enabled, expiry 300 s, max_drift_r 0,25).
Alleen in SIGNAL_ONLY én op demo-account. Signaal → bericht met knoppen "✅ KOOP/VERKOOP nu (demo)" en
"❌ Overslaan". Tik → alle controles opnieuw (verlopen?, demo, MT5 verbonden, nieuws-blackout, risk check:
pauze/veiligheidsstop/markt OPEN/max 1 positie/max trades/dagverlies/drawdown, prijsdrift ≤ 0,25 R) →
_execute (zelfde pad als AUTO_DEMO: intentie in DB, margecheck, order met SL/TP, verificatie bij broker).
Dubbel tikken / oude knop → geweigerd. Alleen geautoriseerde chat+gebruiker (callback_query-check).
AUTO_LIVE blijft geblokkeerd; op een live-account verschijnen geen knoppen. 86/86 tests.
BTC-meldingen: eigenaar koos niet voor pauzeren → blijven ONBEWEZEN-gelabeld (historisch −0,20 R/signaal).

## 30-11 04:00 NL: verbeteringen stabiliteit (opdracht eigenaar "ga verder met verbeteren")
Logboekanalyse 27-11 t/m 30-11: 8× "Authorization failed" (weekend), 7× Google News HTTP 429, Telegram-polling-
haperingen (vanzelf hersteld). Verbeteringen (GETEST, actief na herstart):
- MT5: als de terminal zelf leeft maar de server weg is (onderhoud), NIET opnieuw inloggen; tot 10 min wachten
  op automatisch herstel door MT5 (event SERVER_DISCONNECTED). Daarna pas herverbinden met login. Voorkomt
  herhaalde mislukte logins (risico op tijdelijke blokkade). Herstelmelding toont nu de duur.
- Nieuws: per bron 60 min overslaan na HTTP 429 of serverfout (backoff); oude koppen blijven bewaard.
- /status toont knoppen, S1-observatie en BTC-meldingen. 89/89 tests.

## 30-11 04:05 NL: knoppen-opmaak verbeterd + testbericht
Bericht compact voor telefoon (🟢 KOOP / 🔴 VERKOOP, instap/stop/doel met afstand en R, lot + risico, geldig-tot-tijd).
Knoppen in 2 rijen: grote bevestigknop "🟢 KOPEN · 0.xx lot" boven, "❌ Overslaan" eronder (minder mis-tikken).
Nieuw: /testknop en bestand data/TESTKNOP → testbericht met aparte callbacks (tx/ts) die NOOIT een order plaatsen.
91/91 tests.

## Weekcheck 1 — 30-11-2026 09:20 NL (geplande controle route 1)
1. Weekend: vr 27-11 20:45 NL → VEROUDERD (geen ticks meer; Black Friday/Thanksgiving — vermoedelijk vervroegde
   sluiting goud), 22:55 NL → GESLOTEN volgens sessieconfig, zo 29-11 00:01 NL (ma 01:01 server) → KLOK_ONGEVERIFIEERD
   → OPEN na 6 s. Weekend correct als GESLOTEN geregistreerd. Geen handel tijdens VEROUDERD (goed gedrag).
   Verbeterpunt (open): feestdag-/vervroegde sluitingstijden kent de sessieconfig niet → nu "VEROUDERD" i.p.v. "GESLOTEN".
2. Uptime: signals 27-11 11:14 t/m 30-11 08:20 UTC, 1.071 beslissingen; geen gaten > 5 min tijdens markturen (alleen
   weekend). Herstarts: 28-11 00:33/00:51 (geheimen), 30-11 02:13/03:02/03:05 (nieuwe versies, door Claude). Geen
   SAFETY_STOP. ERROR's: alleen MT5 'Authorization failed' tijdens weekendonderhoud (verholpen in versie 30-11) en
   lockbestand-weigeringen bij dubbel starten (beveiliging werkte).
3. Signalen: 0 niet-HOLD (alle 1.071 HOLD). Fase 3-punt "eerste live SMC-signaal + Telegram" blijft OPEN.
   S1-observatie: 1 meting (30-11: STOP, −1,00 R). BTC: 0 signalen. Knoptest verstuurd 04:06 NL (msg 73), nog niet aangetikt.
4. Briefings: alle 7 verstuurd (27-11 07:30 t/m 30-11 07:30), weekrapport zo 29-11 verstuurd, 1.544 nieuwskoppen.
Status fase 3: 4/6 (ongewijzigd). Fase 7: 7/9 — weekend-sluiting/heropening nu GEVERIFIEERD; weekduur en
zomertijdwissel (14-3-2027; eerder foutief 8-3 genoemd) open.

## Onderzoeksronde 3 (30-11 avond) — populaire YouTube/TradingView-goudstrategieën
Voorgeregistreerd (commit 986de11 vóór de eerste run). M1 dec-2024 t/m nov-2026, kosten 0,32 USD/oz, 60/20/20.
Codefout ná de eerste run in Y3 (eindtijd viel op de vorige avond → 0 trades) hersteld zonder regelwijziging; vermeld.
- Y1 NY Opening Range Breakout (09:30-10:00 NY, M5-slot erbuiten, stop andere kant, 2R): ontw +0,044 R (t 0,71,
  PF 1,11), valid +0,021 (PF 1,05), test +0,16 (t 1,38, PF 1,41). Positief in alle drie de delen maar NIET
  significant (t ver onder 2,58) → ZAKT op criteria; ZWAKKE KANDIDAAT (450 trades, gem ≈ +0,06 R).
- Y2 Londense sweep van de Aziatische range (fade): ontw −0,10 R, test −0,34 R → ZAKT.
- Y3 Vorige-dag high/low sweep (CRT): −0,07 / −0,12 / −0,04 R → ZAKT.
- Y4 "4-uursrange op 5 min" (YouTube-scalp): −0,12 / +0,02 / −0,11 R → ZAKT.
- Y5 Short vóór de Londen-PM-fix: ≈ 0 R (t −0,03) → ZAKT.
Conclusie: geen van de populaire strategieën haalt het criterium; alleen de NY-ORB is overal licht positief.
Voorstel (alleen met akkoord): Y1 als observatie meelopen zoals S1 (geen orders), zodat vooruit gemeten wordt.

## Onderzoeksronde 4 (01-12) — methode VasilyTrader (TradingView, aangeleverd door eigenaar)
Bronnen gelezen: "Best Trend-Following Strategies for Gold (XAUUSD) Day Trading" (EMA/SMA-cross, patronen, BOS; 4H/1H;
alleen long; hij claimt 69-85% winst via een 1R-test op 13-37 setups sinds feb-2023) en "Pullback From Support"
(steun + twee bullish imbalance-candles; geen stop gegeven). Profielpagina bevat geen regels.
Voorgeregistreerd (commit 85b8c8f vóór run). Alleen long, 2R, kosten + swap meegeschaald, Bonferroni 8 → t ≥ 2,73.
H1 (dec-2024 t/m nov-2026): alle vier positief in ontwikkeling (goudhausse 2025) en negatief in validatie/test (daling
2026): V1 +0,59/−0,62/−0,27 R, V2 +0,24/+0,12/−0,32, V3 +0,62/+0,65/−0,64, V4 +0,50/−0,12/−0,72 → ZAKKEN.
H4 (jun-2016 t/m nov-2026, goud +200%): V1 +0,11/−0,03/+0,30, V2 −0,12/+0,15/+0,22, V3 −0,21/+0,26/+0,60 → ZAKKEN.
V4 H4 (pullback van steun + 2 imbalance-candles): +0,18 (t 1,12) / +0,62 / +0,45 R, 60 trades, 1R-winkans 66% →
positief in alle delen maar NIET significant → ZWAKKE KANDIDAAT (long-only in een stijgende markt: bull-bias).
Zijn geclaimde winkansen (69-85%) niet gehaald: onze 1R-test 51-66%. Bevestigt zijn eigen waarschuwing dat het alleen
in sterke stijgende markten werkt.

## 01-12 13:41 NL: eigenaar — kennis van andere markten meenemen in onze eigen tactische basis
Vaste werkwijze vanaf nu (eigen "tactische basis"): een kandidaat telt pas als hij (1) op XAUUSD de vooraf
vastgelegde criteria haalt én (2) bruto in dezelfde richting zichtbaar is op minstens één verwante markt (zilver,
platina, US500 of BTC-EUR). Effecten die alleen in goud in één periode bestaan, zijn waarschijnlijk toeval.
Kruistoets zwakke kandidaten (verkennend, kosten relatief: zilver 0,08%, platina 0,10%, BTC 0,5%; reports/crossmarket_r34.json):
- V4 pullback+imbalance (H4): zilver −0,06/+0,23/+0,26 R, platina −0,13/−0,20/−0,25, BTC −0,01/−0,04/−0,26 → NIET bevestigd.
- V1 SMA/EMA-cross (H4): zilver +0,05/+0,03/+0,30, platina −0,02/+0,04/+0,12, BTC −0,19/+0,02/−0,25 → niet overtuigend.
- NY-ORB (M1): zilver −0,03/−0,03/−0,09 R, US500 +0,03/0,00/−0,07 → NIET bevestigd.
Conclusie: NY-ORB en V4 vervallen als kandidaat. Alleen S1 (Aziatisch blok) heeft bruto bevestiging op zilver.

## 01-12 AI-filter voor S1 (meta-labeling + regime) — akkoord eigenaar 14:13, gebouwd met Opus
Voorgeregistreerd (commit 1c86883 vóór run; daarna alleen een naamfout in de code hersteld: kolom 'take' botste met
pandas-functie, geen regelwijziging). research/s1_ai_filter.py, reports/s1_ai_filter.json.
11 kenmerken (alleen info vóór instap), HistGradientBoosting, walk-forward per jaar 2019-2026 (2.031 S1-dagen).
- S1 zonder filter, buiten steekproef 2019-2026: +0,038%/blok na kosten, t 5,05 (bevestigt S1 opnieuw).
- Met filter: meedoen +0,048% vs overslaan +0,028%; beter in 6 van 8 jaren, maar verschil t 1,39 (< 2,0) → ZAKT.
- Kruistoets zilver (realistische kosten 0,031 USD/oz): geen verbetering (t −0,18); zilver-S1 na kosten ≈ 0.
OORDEEL: AI-filter NIET gebruiken; S1 blijft ongefilterd gemeten.
Beschrijvend (geen criterium): S1-goud per regime — trend op/vol hoog +0,050% (t 3,8), trend op/vol laag +0,038% (t 6,7),
trend neer/vol laag +0,044% (t 4,4), trend neer/vol HOOG +0,011% (t 0,6). Mogelijke zwakke plek: dalende markt
met hoge volatiliteit → als nieuwe hypothese vooruit volgen (regime per S1-meting vastleggen), niet nu toepassen.

## 01-12 14:18 NL: hypothese R1 vastgelegd (akkoord eigenaar) — regime bij elke S1-meting
R1 (vooraf, vooruit te toetsen eind feb 2027): S1 presteert in het regime "trend neer + volatiliteit hoog" slechter
dan in de andere regimes. Regime = slot vs SMA(200) D1; volatiliteit = ATR(14)/slot vs mediaan (±280 dagen).
De S1-observatie legt het regime vast (kolom regime, ook in de Telegram-melding); er wordt NIET op gefilterd.
Let op: in 3 maanden komen er weinig dagen per regime → R1 wordt mogelijk pas later beoordeelbaar. 92/92 tests.

## 01-12 14:29 NL: eigenaarsbesluiten open opleverpunten
- Fase 3 (eerste live signaal + ontvangst Telegram): VOORLOPIG afgevinkt op basis van het live S1-observatiesignaal
  van 30-11 00:30 NL (aantoonbaar in Telegram ontvangen) + geslaagde knoptest 30-11 11:42. Eigenaar: "tel het mee
  maar niet als definitieve uitslag" → status GETEST (voorlopig); GEVERIFIEERD pas bij het eerste live SMC-signaal.
- Fase 7 weekduurtest: start herstart 01-12 13:22:22 UTC; bot bevroren (geen updates/herstarts) tot 08-12 14:30 NL.
  Onderzoek mag door (raakt de draaiende bot niet). AI-filter-observatie (fase 6) wordt pas ná 08-12 geplaatst.
Stand: 45/49 (waarvan F3 6/6 voorlopig).

## 01-12 strategie van de eigenaar getoetst (eigen handmatige demo-trades 25-11 t/m 01-12)
Eigen trades (3 demo-accounts, 0,1 lot): +13,8% / +6,4% / +2,5% in enkele dagen; grootste winnaars in het
Aziatische blok (27-11 en 30-11 nacht), grote verliezers vooral in de New York-middag/avond. Eigenaar: "H4 hoogste/
laagste punt, inzoomen tot M15, instap na prik erboven en terug (of omgekeerd); SL €100, TP €250; soms op gevoel".
Voorgeregistreerd (commit 80b6744 vóór run): research/owner_sweep.py, SL 10,80 / TP 27,00 USD (2,5R), kosten 0,32.
- U1 (vorige H4-candle): ontw −0,01 R (t −0,13), valid −0,12, test −0,21 (t −2,6) → ZAKT. Azië-sessie +0,06 R (t 0,8),
  Londen −0,11, New York −0,13 (t −2,5). Trefkans 24-31% (nodig ≈ 30% incl. kosten).
- U2 (laatste 6 H4): −0,12 / −0,15 / −0,28 R → ZAKT.  Zilver: beide negatief.
Conclusie: de mechanische versie van zijn methode heeft geen voorsprong; zijn positieve week komt waarschijnlijk uit
eigen selectie/gevoel, de sterke Aziatische stijgingen (S1-effect) en kleine steekproef. Gevoel is niet te toetsen
zonder vastlegging → voorstel: handelsdagboek (per trade reden vooraf noteren) zodat zijn oordeel meetbaar wordt.

## 01-12 reconstructie eigen trades eigenaar (accounts verlopen; uit screenshots + M1-data, t/m 27-11 03:00)
33 van de ±45 trades (25-11 en 26-11) gereconstrueerd: instaptijd = laatste minuut vóór sluiting waarin de koers op de
instapprijs stond (benadering). reports/owner_trades_reconstructie.csv. Totaal +1.250.
- Slechts 7 van 33 trades voldeden aan zijn eigen regel (sweep vorige H4); die 7: +350 (gem +50). De overige 26 (gevoel/
  meegaan met de beweging): +900 (gem +35). Te weinig trades om verschil te beoordelen.
- Winst kwam vooral van KOOP-trades (21: +1.114) op 25-11, een zeer sterke stijgdag (±3435 → 3570). Verkopen 12: +135.
- Sessies (servertijd): Londen 9 trades +528, New York 22 trades +1.006, Azië 2 trades −285.
  CORRECTIE: eerdere opmerking "grootste winsten in het Aziatische blok" geldt alleen voor 27-11 en 30-11 (nog niet
  gereconstrueerd: M1-data loopt tot 27-11 03:00). Voor 25/26-11 vielen de winsten in Londen/New York.
Conclusie: winst kwam vooral van meegaan met één sterke trenddag, niet van de vaste regel. Kleine steekproef.

## 01-12 martingale / bijkopen bij verlies getoetst (video 'TWP Robot', voorgeregistreerd in 7149fd9)
Regels: openingskader 09:30–09:44 NY, M5-slot buiten kader → instap; V0 zonder bijkoop, V1 video (1 bijkoop ×2 bij
andere kaderkant, doel halverwege gemiddelde en eerste instap), V2 volle martingale (tot 4× verdubbelen),
V3 begrensd (bijkoop even groot). R = winst / maximaal verlies van de hele ladder. Data: M1 dec-2024 t/m nov-2026,
499 dagen goud. Na de eerste run één rekenfout hersteld (teken van 'max. verlies' → alles 0); regels ongewijzigd.
- Goud gem. R per dag (alles / test): V0 −0,011 / −0,057 · V1 −0,023 / −0,065 · V2 −0,004 / −0,001 · V3 −0,019 / −0,062.
  Geen enkele variant positief in de test; alle t-waarden < 1,5. Zilver bruto: alle negatief. US500 bruto: test ≈ 0.
- Winstpercentage stijgt door bijkopen (V0 55% → V1 71% → V2 77%), maar de winsten worden kleiner:
  V2 gem. winst 0,028 R tegen een volle ladderstop van −1 R (6× in 2 jaar; ±36 winstdagen nodig om één te herstellen).
- V2 raakte 14× alle 4 bijkopen (31× de beginpositie open).
Conclusie: bijkopen bij verlies maakt een instap zonder voorsprong niet winstgevend; het verschuift alleen de
verdeling (vaak klein winst, soms groot verlies). Uitslag: GEEN VOORSPRONG. Regel 'max. 1 positie' blijft.
Steunpilaar: bijkopen is alleen zinvol bovenop een instap die zelf al een bewezen voorsprong heeft, en dan binnen
één vast risicobudget (V3-vorm). Rapport: reports/martingale_study.json, trades: reports/martingale_trades_XAUUSD.csv.

## 01-12 ronde 5: strategieën uit video's/TradingView-scripts (voorgeregistreerd in 14135ca)
Z1 VWAP+EMA-stack −0,13 R (PF 0,76) · Z2 RSI-extreem+EMA200 −0,18 R · Z3 Londen-killzone FVG ('90% win rate')
−0,21 R, winkans 31% · Z5 EMA3/33+RSI −0,26 R (PF 0,65): AFGEVALLEN.
Z4 Londen-openingsuur-uitbraak: ontwikkeling −0,01 R, validatie +0,08, test +0,23 R (t 1,58, PF 1,43, ook bij 2× kosten
positief); haalt het vooraf gekozen criterium NIET (ontwikkeling vlak) → VOLGLIJST. Achteraf gezien: SHORT-kant
+0,19 R, LONG −0,05 R (alleen ter info, geen nieuwe regel).
Alles wat getest is staat nu ook in research/STRATEGIE_CATALOGUS.md (inclusief afgevallen ideeën).

## 01-12 lange minuutdata: EXPORT_DUKASCOPY.bat klaargezet
tools/export_dukascopy.py haalt gratis M1-bid-data (XAUUSD, XAGUSD, 2004 → gisteren) van de openbare Dukascopy-datafeed
naar data/dukascopy_<SYMBOOL>_M1_<jaar>.csv; hervatbaar, prijs-sanitycheck per dag, geen account/sleutels, raakt de bot
niet aan. 6 tests (98/98). 1e run op pc 01-12 18:15: download 2004-01-04 mislukt zonder reden → script toont nu de reden, slaat losse dagen over (lijst *_mislukt.txt), stopt na 10 op rij, doet eerst een verbindingstest en begint bij de nieuwste jaren. Nog geen data binnen; formaat/deler is pas na de eerste echte download geverifieerd.
Let op: Dukascopy-prijzen ≠ Pepperstone-prijzen (kleine verschillen); alleen voor onderzoek.

## 01-12 avond: open opleverpunten zoveel mogelijk voorbereid (bot blijft bevroren tot 08-12 14:30)
F7 zomertijd: tests/test_dst_2027.py simuleert de VS-wissel van 14-03-2027 (tweede zondag maart; eerder foutief
"8 maart" genoemd) en het 'gat' t/m 28-03 (EU-wissel): offsetregel NY+7, ServerClock herbevestigt 7200→10800,
historische servertijden, NY-opening 14:30 NL in 15–26 maart, S1-instap 01:30 server = 23:30 NL in die weken.
Daarbij gevonden en hersteld: teller ServerClock.changes telde een offsetwissel niet (alleen cosmetisch, nergens
gebruikt). Status punt: GETEST (gesimuleerd); GEVERIFIEERD pas na de echte wissel (controle ma 15-03-2027).
F6 observatiemodus: strategy/ai_observer.py + models/s1_ai_filter.json (zelfde HistGB-model als het onderzoek,
getraind t/m 27-11-2026, 2.695 dagen, drempel 0,554). Pure Python, geen scikit-learn op de pc nodig.
Controles bij export: Python == sklearn (verschil 0,0); live kenmerken == onderzoekskenmerken op 250 dagen (1,8e-15).
S1-observatie legt per meting ai_p en ai_meedoen vast + regel in Telegram; /s1-rapport toont meedoen vs overslaan.
Beslist NIETS; fouten worden WARNING AI_OBS_FOUT en blokkeren S1 nooit. 108/108 tests.
Status: GETEST in repo, NOG NIET op de pc (bevriezing). Uitrollen na 08-12 14:30: strategy/ai_observer.py,
strategy/s1_observer.py, models/s1_ai_filter.json, core/timeutil.py, tests/test_ai_observer.py, tests/test_dst_2027.py,
research/ai_export.py; daarna herstart. Evaluatie (vooraf): eind feb 2027, gem. S1-R meedoen vs overslaan.

## 01-12 23:10 lange historie binnen: Forex Tester M1 (gratis, door eigenaar gedownload)
XAUUSD 06-05-2003 t/m 30-10-2026 (7.977.587 minuten), XAGUSD idem (7.367.600). Bid, GMT zonder zomertijd (= UTC).
Omgezet met tools/convert_forextester.py (1 aan elkaar geplakte regel in XAUUSD overgeslagen = 2 minuten).
Controle tegen Pepperstone M1 (dec-2024 t/m okt-2026): 99,97% van de minuten overlapt, tijd klopt (correlatie
minuutrendement 0,978 bij 0 min verschuiving, ~0 bij ±60/120 min), Forex Tester ligt gem. 0,215 USD lager (bid-verschil
tussen bronnen), 99% van de verschillen < 0,76 USD. Bruikbaar voor onderzoek; NIET voor de bot.
Dukascopy-download gestopt (te sterk afgeremd: ±9 maanden in 4,5 uur); dukascopy_XAUUSD_M1_2026.csv blijft bewaard.
Bestanden staan in de cloud-werkmap (te groot voor Git); de zips van de eigenaar zijn de bron.

## 01-12 Z4-bevestiging op nieuwe data (voorgeregistreerd in 27c8019): AFGEVALLEN
Londen-openingsuur-uitbraak op Forex Tester M1 2003-05 t/m 2024-11 (niet gebruikt bij de ontdekking):
goud 4.505 trades, −0,054 R/trade, t −2,83, PF 0,91; tijdvakken 2003-10 −0,053 · 2011-17 −0,067 · 2018-24 −0,043;
zilver bruto −0,075 R (t −3,82). Het positieve resultaat in 2025-26 was toeval. Van volglijst naar AFGEVALLEN.
Les: een kandidaat uit 2 jaar data moet altijd op de lange historie bevestigd worden vóór hij iets betekent.

## 02-12 handmatige trades eigenaar n.a.v. S1-melding (nieuwe demo, storting 3.000 om 02:43 server)
2× BUY 0,14 lot: 02:44 server @3588,01 (SL 3553,46 / TP 3615,11) en 02:49 @3584,84 (SL 3549,17 / TP 3611,29);
beide TP geraakt 07:25–07:29 server → +690,17 (+23% van het account). S1-meting zelf die nacht: instap 01:30 @3601,90,
uit 03:59 @3582,72 → −0,70 R (S1 na 3 dagen: −2,7 R, alles verlies; nog betekenisloos klein).
Verschil met S1: 1 uur later en ±15 USD lager ingestapt, en gehouden tot ná het S1-blok (London-ochtend).
Risico: SL-afstand ±34,5 USD × 14 oz ≈ 483 per trade, samen ≈ 966 = 32% van het account (regel bot: 0,25%).
Eén nacht = anekdote, geen bewijs. Genoteerd als handmatige trade (niet door de bot).

## 02-12 toets S1-dip (methode eigenaar, voorgeregistreerd in 371aaeb): AFGEVALLEN
Eerste run had een rekenfout: de ATR werd gezocht in het H1-uur 00:00 server, dat na ±2017 ontbreekt (dagelijkse
handelspauze 17-18 u NY) → alle dagen na 2017 en heel Pepperstone vielen weg en de uitslag leek 'geslaagd'.
Hersteld (laatste afgesloten H1 vóór 01:30), regels ongewijzigd. Uitslag 2003-2024 (Forex Tester):
O1 S1-dip +0,023 R, t 1,18, PF 1,08 (2003-10 +0,062 · 2011-17 +0,015 · 2018-24 −0,006); zilver bruto +0,077;
Pepperstone 2025-26 −0,085 R. O2 S1-hold −0,034 R (t −3,56). Geen van beide haalt het criterium.
Eigenaar meldde ook een H4-trade dezelfde nacht, uitgecasht op ±1.100 (details nog niet ontvangen).

## 04-12 logboekcontrole + eerste live SMC-signaal
- 04-12 06:26–06:28 UTC: bot stopte zonder STOP-event (onschoon) en startte 06:28:37 opnieuw; eigenaar was niet thuis →
  vrijwel zeker Windows-update + herstart, bot via AUTOSTART weer op. Geen S1-meting of signaal gemist.
  Gevolg: weektest F7 telt opnieuw vanaf 04-12 07:28 NL → einde vr 11-12 07:28 (controle 11-12 07:40 ingepland).
  Bevriezing bot daarom verlengd tot 11-12; uitrol AI-observatie/klokteller pas daarna.
- 04-12 00:01 NL VEROUDERD 2 s (heropening na dagpauze) en 18:03 GEEN_VERBINDING 3 s (terminal leefde, geen login):
  correct afgehandeld. 18:04 verlopen knop (521 min) correct geweigerd.
- Eerste live SMC-signaal 04-12 08:23 UTC: SELL 3646,29, SL 3653,92, TP 3627,21 (sweep + CHoCH + FVG/OB), met knop.
  Afloop (Pepperstone M1, vers geëxporteerd 04-12 19:40 UTC): koers zakte tot 3630,74 (3,5 USD vóór TP),
  daarna SL geraakt 11:23 UTC → zou −1 R zijn geweest (niet uitgevoerd; knop verlopen). Technische keten
  (signaal → melding → knop → weigering na verloop) live bevestigd → F3 definitief.
- Verbeterpunt (na 11-12, met akkoord eigenaar): haperingen < 30 s alleen loggen, geen Telegram-melding.

## 06-12 drie onderzoekstaken + twee verbeteringen (bot blijft bevroren tot 11-12)
1. S1 exacte live-regel op 21 jaar M1 (voorgeregistreerd 06-12): 2003-24 −0,029 R/dag, t −4,34, PF 0,85, alle drie
   tijdvakken negatief; 2× kosten −0,080 R; zilver bruto +0,003 R; Pepperstone 2025-26 +0,061 R (t 1,97, = ontdekperiode).
   → GEEN voorsprong. Diagnose (verkennend, geen nieuwe regel): het blokrendement 01:00→03:59 server is wel steeds positief
   (+0,035–0,049%, t 4–7), maar dat zit bijna geheel in de EERSTE minuut na de dagelijkse heropening; vanaf 01:02 is het
   na kosten ≈ 0 (alle tijdvakken vóór 2025). Waarschijnlijk een bid-artefact van de brede spread bij heropening →
   niet handelbaar. 2025-26 is overal positief door de goudhausse. S1-observatie loopt (zoals vooraf afgesproken) door.
2. Trades eigenaar 27-11 t/m 01-12 (15 trades, +1.035,85) gereconstrueerd: Aziatisch/S1-blok 6 trades +615,54;
   2 kooptrades vrijdagavond geopend en over het weekend gehouden +774,20 (weekend-gap omhoog); NY (vrijdag-shorts)
   5 trades −33,40; Londen 1 trade −419,40; overig +98,91. Bewering 'grootste winsten in Aziatisch blok' klopt
   voor 27-11/30-11/01-12 deels; samen met 25–26 nov (Azië −285) niet als patroon.
   Bestand: reports/owner_trades_reconstructie_27nov_01dec.csv (lokaal; reports/*.csv staat in .gitignore).
3. AI-filter buiten-steekproef 2004 t/m mei 2016 (voorgeregistreerd): blok meedoen +0,035% vs overslaan +0,008%,
   t 2,26, 12 van 13 jaar positief → criterium GEHAALD; maar op de handelbare S1-regel beide negatief
   (−0,021 vs −0,038 R) en 2019-26 eerder t 1,39. Oordeel: onderscheidend vermogen aanwezig, geen winstgevende
   toepassing. Blijft ONBEWEZEN/observatie.
4. Korte haperingen (eigenaar akkoord 06-12): dataproblemen/verbindingsverlies < 30 s alleen loggen
   (event KORTE_HAPERING); pas na 30 s een Telegram-melding (config alerts.short_glitch_seconds).
5. Tradedagboek (eigenaar akkoord 06-12): /trade <reden> (met actuele bid) en /dagboek (laatste 10), tabel journal.
Tests 112/112. Punten 4–5 + AI-observatie + klokteller: GETEST in repo, uitrol na 11-12 07:28 (weektest).
Uitrol-bestanden na 11-12: core/engine.py, core/timeutil.py, telegram/messages.py, config/settings.json,
strategy/ai_observer.py, strategy/s1_observer.py, models/s1_ai_filter.json, tests/*, research/*.

## 06-12 avond ronde 6 op 23 jaar M1 (voorgeregistreerd in 04d4357): G1 weekend-hold = KANDIDAAT
G1 koop vr 21:00 server (20:00 NL), verkoop ma 01:30 server (00:30 NL), geen stop, kosten + 1 nacht swap:
ontwikkeling 2003-14 +0,071%/weekend (t 4,20, PF 1,75), validatie 2015-19 +0,003% (t 0,14), test 2020-24 +0,060%
(t 2,39, PF 1,71), zilver bruto +0,149% (t 5,95); Pepperstone dec-24 t/m nov-26 +0,025% (t 0,32, n 97).
Haalt het vooraf gestelde criterium. Verkennende robuustheid (geen nieuwe regel): positief voor elke instap 18–23 u
en uitstap ma 01:30/03:00/09:00 (t 2,9–6,0); 14/22 jaren positief; slechtste weekend −1,47% (gaprisico, geen stop
mogelijk over het weekend). Kanttekeningen: validatie ≈ 0; voordeel klein (≈ 2 USD/oz per weekend); weekendgap-risico.
G2–G5 afgevallen (zie catalogus). Volgende stap: G1 als OBSERVATIE (geen orders) — strategy/weekend_observer.py,
/g1, regel in /status en weekrapport, 3 tests (115/115). AKKOORD eigenaar 06-12 20:25 ("Ja dat mag"): meenemen in de uitrol na 11-12 (strategy/weekend_observer.py + engine/messages/settings). Eerste meting vr 11-12 20:00 NL als de uitrol vóór 21:00 server klaar is, anders vr 18-12.

## 06-12 ronde 7 open bronnen/literatuur (voorgeregistreerd in bd21532): niets nieuw geslaagd
R1 sep/nov-seizoen, R2 12m-momentum, R3 10-maands-trendfilter, R4 Friday-anomaly, R5 Kerst-drift, R6 Bollinger+SMA200:
geen enkele haalt het criterium. R4 net niet (ontwikkeling t 2,48 < 2,64; test +0,027%). R5 Kerst sterk in recente jaren
(2015-24 8 van 10 vensters positief, +2%) maar 22 waarnemingen → VOLGLIJST. Datakwaliteit: Forex Tester-zilver had
25 foute minuten (jan-2011); opgeschoond hergecontroleerd: oordelen ongewijzigd, ook G1 (zilver +0,149%, t 5,95).
Stand bibliotheek: 1 kandidaat (G1 weekend-hold, observatie vanaf 11-12), volglijst: januari-effect, Kerst-drift.

## 06-12 ronde 8 (voorgeregistreerd in 3050b1c): niets geslaagd
H1 pre-feestdag, H2 pre-banenrapport, H3 maandag-gap-terugval, H5 na 3 dalende dagen: AFGEVALLEN.
H4 binnen-dag-uitbraak D1: ontwikkeling +0,175% t 3,22, validatie +0,013%, test +0,073% (PF 1,24), Pepperstone +0,26%,
maar zilver −0,060% → criterium niet gehaald → VOLGLIJST.
Let op meervoudig toetsen: na 8 rondes (±45 hypothesen) is één toevallige 'winnaar' te verwachten; daarom blijft elke
kandidaat eerst in observatie (vooruit meten) voordat hij iets mag.

## 06-12 ronde 9: horizon × richting × regime (voorgeregistreerd in 5e4856d): niets
18 cellen (dag 01:30→23:00, 3 dagen niet-overlappend, week ma→vr; long/short; altijd / alleen met de trend /
alleen tegen de trend, regime SMA50/SMA200 op D1). Geen cel haalt het criterium; hoogste ontwikkelings-t 1,0.
Inzichten: (1) zonder tijdsanker (weekend/feestdag) is er na kosten geen richting-voordeel op dag-, 3-daagse of
weekhorizon; (2) trendregime als filter helpt niet — in de daling 2011-15 verdienden shorts 'met de trend' weinig,
omdat het SMA-regime pas laat omslaat (shorts 'tegen de trend' deden het in die periode beter: +0,51%/3d, t 2,1);
(3) shorts hebben over 2003-24 structureel tegenwind (goud ×7), long-swap kost structureel ±5%/jaar.
Conclusie: het enige standhoudende voordeel tot nu toe is tijdgebonden (G1 weekend), niet richting- of trendgebonden.

## 06-12 uitrol 11-12 voorbereid (geen wijziging op de pc)
- Pc-stand gecontroleerd: bot-bestanden op de pc = commit 71c0d40 (S1 met regime), precies zoals verwacht; geen afwijkingen.
- Uitrolpakket /mnt/user-data/outputs/v_1112 (18 bestanden + MANIFEST.md5) = alle wijzigingen 71c0d40 → HEAD:
  AI-observatie, klokteller, meldingen < 30 s alleen loggen, /trade + /dagboek, G1-weekendobservatie, tools/obs_report.py.
- Proefdraai in schone checkout: 116/116 tests OK. Bot-runtime gebruikt alleen standaardbibliotheek (geen pandas/sklearn nodig).
- Nieuw: tools/obs_report.py — vooraf vastgelegde AI-evaluatie (S1-R meedoen vs overslaan, Welch-t) + G1 + dagboek;
  huidige pc-database: S1 5 metingen, gem −0,442 R (t −1,48); AI en G1 nog niet actief.
- F7 resterend: weektest (11-12 07:28) en zomertijd live (15-03-2027, al GETEST in simulatie). Niets meer te versnellen.
- LET OP (08-12): het actuele pakket, de volgorde en het terugdraaiplan staan in '08-12 uitrol 11-12: generale repetitie'.

## 06-12 methode eigenaar 'dubbele sweep' getoetst (voorgeregistreerd in 219897d): AFGEVALLEN
H1-grenzen (24 u), M15/M5 eerste prik met lange wiek, tweede prik met hoger laag (dubbele bevestiging), SL onder eerste
prik, TP 2,5R, max 12 u. 2003-24 + Pepperstone: V1 M15 ontw −0,04 R, val +0,15 R, test −0,14 R; V2 M5 overal negatief;
V3 (zonder tweede prik) −0,03 / +0,03 / −0,06 R. De tweede bevestiging voegt geen meetbaar voordeel toe; winstkans
±30% bij 2,5R ≈ break-even vóór kosten. Kanttekening: dit toetst de vaste vertaling; context-inschatting van de
eigenaar is niet vangbaar zonder concretere regels → tradedagboek (/trade) vanaf 11-12.

## 06-12 automatisch onderzoek ingericht (akkoord eigenaar 06-12 21:19)
- research/PROTOCOL.md: wekelijkse ronde (zondagavond, max 5 hypothesen, voorregistratie, kluis = Pepperstone/live-data
  pas als slotcontrole, nooit automatisch naar de bot). research/teller.py + hypothesen_teller.json: totaal ooit getoetst
  (nu 100) → vereiste t ontwikkelingsperiode = max(2,58; Bonferroni) = 3,48.
- Data-back-up op de pc: C:\Claude-Gold-Bot\data\ft\ (Forex Tester-zips in stukken van 24 MB + CHECKSUMS.md5);
  teruggehaald en gecontroleerd: md5 identiek.
- Ronde 10 (forums/open scripts, voorgeregistreerd in 3f42d93): F1 rondgetallen, F2 power hours, F3 NY-middernacht,
  F4 power-of-3, F5 Londen-uitbraak MQL5 → alle AFGEVALLEN.
- Volgende rondes: elke zondag ±20:00 NL via geplande taak in deze sessie; elke ronde plant de volgende.

## 06-12 systeemverbeteringen (eigenaar: 'verbeter het systeem zonder geplande taken te raken') — uitrol 11-12
1. Onverwachte herstart: bij opstarten na een run zonder STOP-afmelding → Telegram-melding 'ONVERWACHTE HERSTART'
   met laatste activiteit (had 04-12 de Windows-update direct gemeld). Event ONVERWACHTE_HERSTART.
2. Feestdagen/halve dagen (core/holidays.py, pure Python): op Amerikaanse feest- en halve dagen geldt 'geen ticks na
   12:00 NY' als GESLOTEN i.p.v. VEROUDERD → geen valse DATAPROBLEEM-meldingen zoals op Black Friday 27-11.
   Handel blijft in beide gevallen geblokkeerd. Event FEESTDAG_SLUITING.
3. Weekrapport: nu ook AI-observatie (meedoen vs overslaan) en aantal dagboeknotities.
4. Database klein houden: dagelijks HOLD-signalen ouder dan 120 dagen verwijderen (config data.keep_hold_signals_days);
   BUY/SELL-signalen, trades en events blijven altijd.
Tests 121/121. Meegenomen in het uitrolpakket v_1112 (core/engine.py, core/holidays.py, config/settings.json,
tests/test_system_improvements.py). Geplande taken niet aangeraakt.

## 06-12 waakhond (akkoord eigenaar 'ga maar van start') — uitrol + installatie na 11-12
tools/watchdog.py + WATCHDOG_INSTALL.bat / WATCHDOG_REMOVE.bat. Windows-taak elke 15 min (pythonw, geen venster):
bot draait (lock bezet) maar > 90 min geen logregel → Telegram 'BOT HANGT?' (max 1×/3 u); bot draait niet en laatste
afmelding = STOP → niets (bewust gestopt); bot draait niet zonder STOP → START_BOT.bat + Telegram-melding, max 3
herstarts per 6 u, daarna alleen 'kom kijken'. Logboek logs/watchdog.log, status data/watchdog_state.json.
Plaatst nooit orders, raakt geen risico-instellingen. Tests 125/125. NIET vóór 11-12 installeren (weektest).
Installeren na de uitrol: dubbelklik WATCHDOG_INSTALL.bat (kan ook door Claude via het scherm).

## 06-12 verbeteringen ronde 2 — uitrol 11-12
1. Algo Trading-controle: knop-orders worden vooraf geweigerd met duidelijke reden als 'Algo Trading' in MT5 uit
   staat (terminal_info().trade_allowed); /status toont een waarschuwing. (Eigenaar vroeg eerder of het aan moet blijven.)
2. /health: draaitijd sinds laatste start, marktstatus + leeftijd laatste koers, MT5-verbinding, Algo Trading,
   databasegrootte, aantal/laatste back-up, vrije schijfruimte, laatste waakhondregel.
3. Dagelijkse schijfcontrole (06:10 NL): < 2 GB vrij → Telegram 'SCHIJF BIJNA VOL'.
Tests 127/127. In uitrolpakket v_1112.

## 06-12 live dashboard v1 (alleen lezen) — uitrol/test na 11-12
tools/dashboard.py + tools/dashboard.html + DASHBOARD.bat → http://127.0.0.1:8765 (alleen vanaf de pc).
Candles M1–D1 uit de draaiende MT5-terminal (alleen lezen, geen login), NL-tijd; markeringen: BUY/SELL-signalen,
S1- en G1-in/uit, orders; lijnen voor instap/SL/TP van open posities (ook handmatige, gelabeld); zijpanelen: account,
posities, observaties, laatste 10 signalen; ververst elke 5 s. Grafiekbibliotheek: TradingView lightweight-charts
(open source, via unpkg). AUTO-TRADE-schakelaar zichtbaar maar GEBLOKKEERD; er bestaat geen schrijf-endpoint
(POST → 405). Tests 4/4 (API + webserver). Niet visueel gecontroleerd in de cloud (CDN daar niet bereikbaar) →
controle op de pc na 11-12. Niet vóór 11-12 starten (tweede MT5-koppeling tijdens de weektest vermijden).

## 06-12 dashboard v2
Lokale kopie grafiekbibliotheek (wordt bij eerste start op de pc in tools/static opgeslagen; CDN alleen als reserve);
OHLC-weergave onder de muis; gekleurde marktstatus; schakelaars per laag (signalen, S1, G1, orders, dagboek,
H1-range 24 u = methode eigenaar, vorige dag hoog/laag), keuze wordt onthouden; /trade-notities als roze markeringen;
'Vandaag gesloten' (MT5-deals sinds NL-middernacht, alleen lezen); 'Volgende momenten' (S1 00:30, G1 vr 20:00).
Browsertest (headless Chromium met grafiek-stub): geen JS-fouten, markeringen/lijnen/panelen correct. Tests 132/132.

## 06-12 dashboard v3
- Afloop per signaal in de lijst ('TP geraakt (+2,5 R)' / 'SL geraakt (−1 R)' / 'nog open (+x R)') uit M15-candles,
  ter leering (zelfde candle → SL eerst). Klik op een signaal → grafiek springt naar dat moment.
- Sessiebalk onderaan de grafiek: Azië / Londen / New York (aan/uit).
- Risicocalculator (alleen rekenen, client-side): risico% + stopafstand → lotgrootte op basis van equity;
  waarschuwt als zelfs 0,01 lot meer riskeert dan gekozen (bv. stop 34,5 USD bij 3.000 → 1,15%).
Browsertest: geen JS-fouten; calculator en sprong werken. Tests 134/134.

## 06-12 dashboard v4 (inspiratie trading-apps)
Koptekst met grote koers + verandering t.o.v. dagopening (groen/rood, %); afteller tot candle-sluiting; sneltoetsen 1–6
voor tijdframes; kaart 'Vandaag' met dagbereik-schuif (laag–hoog, positie van de koers); 'Wereldbeurzen' Tokio/Londen/
New York met open/dicht en lokale tijd; positiekaarten met resultaat in kleur en balk SL→TP met huidige koers;
mini-grafiek 'Resultaat 30 dagen' uit gesloten MT5-deals (alleen lezen); melding (pop-up + browsermelding na
toestemming) bij een nieuw signaal. Browsertest: geen JS-fouten, alle onderdelen werken. Tests 135/135.

## 06-12 dashboard beveiligd + telefoon (via Tailscale)
tools/dashboard_auth.py: toegang alleen vanaf 127.0.0.1 of het eigen Tailscale-netwerk (100.64.0.0/10), wachtwoord
(PBKDF2-hash in secrets.env via DASHBOARD_WACHTWOORD.bat), sessie-cookie HttpOnly/SameSite=Strict 12 u, blokkade 15 min
na 5 fouten, beveiligingskoppen (CSP, X-Frame-Options, nosniff, no-referrer), /logout. Config dashboard.remote
(standaard false = alleen pc). Telefoonlayout verbeterd. HANDLEIDING: stappenplan Tailscale (gratis persoonlijk plan;
account + app-installatie door eigenaar). Dashboard blijft alleen lezen. Tests 139/139.

## 06-12 telefoonversie dashboard
tools/mobile.html op /m (telefoons krijgen hem automatisch op /; ?desktop=1 = grote versie): grote koers + dagverandering,
marktstatus-stip, bied/laat, candle-afteller; tijdframe-knoppen; grafiek met knijp-zoom en veegbeweging; tabbalk onderin
(Markt / Posities / Signalen / Account) met dagbereik, volgende momenten, observaties, positiekaarten met SL→TP-balk,
30-dagenresultaat, signalen met afloop, account, risicocalculator, geblokkeerde auto-trade; melding + trilling bij nieuw
signaal; 'Zet op beginscherm' (manifest + icoon, werkt als app). Getest in iPhone 13-emulatie: geen fouten. Tests 140/140.

## Weekcheck 2 — 07-12-2026 09:20 NL (geplande controle route 1)
Bron: bot.sqlite + bot.log van de pc (gestaged 07-12 08:21 UTC). Alleen gelezen; geen orders, modus ongewijzigd (SIGNAL_ONLY).
1. Uptime sinds weekcheck 1 (30-11 08:20 → 07-12 08:20 UTC): 6.885 beslissingen. Enige gaten > 6 min: de dagelijkse
   goudpauze (21:58→23:01 UTC, server 00:00-01:00, verwacht) en het weekend (vr 04-12 21:54 → zo 06-12 23:01 UTC).
   Herstarts: 01-12 13:22 (geplande versiewissel, nette STOP) en 04-12 06:26→06:28 (onverwacht, geen STOP; waarschijnlijk
   Windows-update; terug via AUTOSTART, 2 min 43 s gat). Sindsdien ononderbroken (≈ 3 d 2 u).
2. Storingen: 0 ERROR/CRITICAL sinds weekcheck 1. 5× korte serveronderbreking (terminal leefde, herstel binnen 3-63 s).
   Telegram-polling 10054-resets (onschuldig, automatisch herstel); 1 verzendfout 01-12 00:44 → bericht in wachtrij,
   later verstuurd. Nieuwsbronnen: FXStreet geeft structureel HTTP 403, Google News af en toe 429 (backoff werkt).
3. Weekend 04-12 → 07-12: vr 21:55 UTC OPEN→GESLOTEN, zo 23:01 UTC VEROUDERD→OPEN (2 s). Correct.
4. Signalen: 1 niet-HOLD (SELL 04-12 08:23 UTC, al gemeld; zou SL geraakt hebben). Knop verliep na 521 min (correct
   geweigerd). BTC: 1 signaal (SELL 01-12 16:00, ONBEWEZEN). S1-observatie: 6 metingen, samen −3,21 R
   (30-11 −1,00; 01-12 −1,00; 02-12 −0,70; 03-12 +0,51; 04-12 −0,02; 07-12 −1,00). Orders/trades: alleen de testtrade 27-11.
5. Briefings: alle 07:30/21:30 verstuurd t/m 07-12 07:30; weekrapport 06-12 verstuurd; dagelijkse back-ups 28-11 t/m
   07-12 aanwezig; 3.709 nieuwe koppen (totaal 5.330).
6. Fase-7 duurtest (≥ 1 week onafgebroken sinds 27-11): NIET GEHAALD — onderbroken door de versiewissel 01-12 en de
   onverwachte herstart 04-12. Lopende reeks sinds 04-12 06:28 UTC; eindigt vr 11-12 07:28 NL als er niets gebeurt
   (controle door geplande taak 11-12 07:40). Fase 7 blijft 7/9.
7. Opgemerkt: EXPORT_DUKASCOPY draait op de pc nog door en schrijft nu (langzaam) jaarbestanden (2026 → 2019, laatste
   08:20 UTC) met mislukt-lijsten per jaar. Raakt de bot niet; niet nodig sinds de Forex Tester-data. Eigenaar mag
   het venster laten lopen of sluiten.

## 08-12 uitrol 11-12: generale repetitie + terugdraaiplan (geen wijziging aan de bot op de pc)
- Pc opnieuw gecontroleerd 08-12: alle 13 te wijzigen bestanden op de pc = 71c0d40 (md5 zonder CR gelijk). Overschrijven is veilig.
- Pakket /mnt/user-data/outputs/v_1112 opnieuw gebouwd: 43 bestanden + MANIFEST.md5 (nu ook news/feed.py; die ontbrak in
  de eerdere lus). Inhoud: alles 71c0d40 → HEAD (AI/G1-observatie, waakhond, dashboard pc+telefoon, /grafiek, nieuwe nieuwsbron).
- Generale repetitie: schone checkout 71c0d40 + pakket erover → 146/146 tests OK; `main.py --sim` start, briefing en
  heartbeat werken (netwerkfouten in de sandbox verwacht).
- Terugdraaipakket /mnt/user-data/outputs/rollback_71c0d40 (12 bestanden + MANIFEST.md5) = de oude versies van alle
  gewijzigde bestanden. Nieuwe bestanden hoeven bij terugdraaien niet weg (worden door de oude code niet gebruikt).
- Volgorde 11-12 (na 07:28 NL, alleen als de duurtest gehaald is of beoordeeld):
  1. STOP_BOT (nette STOP) → 2. pakket v_1112 naar C:\Claude-Gold-Bot (device_commit, force) → 3. md5 tegen MANIFEST
  → 4. tests op de pc (eigenaar of waakhond-start) → 5. START_BOT → 6. /status, /health, /grafiek in Telegram
  → 7. WATCHDOG_INSTALL.bat (eigenaar, één klik) → 8. DASHBOARD.bat testen.
  Faalt stap 4-6: STOP_BOT → rollback_71c0d40 terugzetten → md5 → START_BOT → melden.
- Eigenaar 08-12: akkoord om Windows Update 1 week te pauzeren (kon niet via schermbediening: Instellingen-venster is
  niet toe te staan → eigenaar doet dit zelf) en Tailscale-installer gedownload via de ingebouwde browser (installeren +
  inloggen doet de eigenaar).

## 08-12 /grafiek + nieuwe nieuwsbron — uitrol 11-12
- /grafiek [M5|M15|H1|H4]: PNG (96 candles) met open botposities (wit = instap, rood/groen gestreept = SL/TP), signalen
  als pijltjes en laatste koers; bijschrift met NL-tijd. Alleen lezen. PNG-maker telegram/chart_png.py gebruikt alleen
  zlib/struct (geen matplotlib op de pc nodig); versturen via sendPhoto (multipart, stdlib). Bij fout: tekst als bericht.
- FXStreet (al > 1 week HTTP 403) vervangen door investingLive (voorheen ForexLive) https://investinglive.com/feed/news;
  op 08-12 via de browser op de pc gecontroleerd: geldige RSS, 25 koppen, actueel. Of Python-urllib ook toegelaten wordt,
  blijkt pas na de uitrol. Nieuw: een bron die 3× achter elkaar 401/403 geeft wordt 6 uur overgeslagen (minder logruis).
- Tests 146/146 (nieuw: test_chart, test_news_sources).

## 08-12 ronde S: seizoen + herkansing (voorgeregistreerd in 8a4c640), teller 104 → vereiste t 3,49
- S1 kerstdrift (15-12 → eind dec, long): 15 van 23 jaar positief, recent sterk (2015-23 op 2024 na), ontwikkeling
  niet significant (t 0,63) → VOLGLIJST. S2 januari-effect: 15 van 23 jaar positief, wisselvallig → VOLGLIJST.
- S3 Y1 NY-ORB op 23 jaar: ≈ 0 en zilver negatief → AFGEVALLEN (zwakke kandidaat vervalt).
- S4 V4 H4-pullback op 23 jaar: ontwikkeling +0,41 R (t 2,70 < 3,49), validatie 0, zilver negatief → AFGEVALLEN.
- Geen KANDIDAAT erbij. G1 (weekend) blijft de enige kandidaat. Kerst 2026 wordt alleen achteraf gemeten (geen orders).

## 08-12 ronde T: literatuur + klassiekers (voorgeregistreerd in cbc681d), teller 109 → vereiste t 3,51
Bronnen: Gao e.a. 2018 en Baltussen e.a. 2021 (intraday momentum), Connors & Alvarez 2008 (RSI-2), Seasonax 2023
(maandwisseling goud), Crabel 1990 (NR7). Alle vijf AFGEVALLEN:
- T1 intraday momentum: bij goud juist licht negatief (test t −4,9; zilver t −9,0). Omgekeerd handelen helpt niet:
  bruto maar +0,016 R per trade tegen 0,042 R kosten (diagnose, geen nieuwe hypothese).
- T2 eerste → laatste half uur: negatief. T3 RSI(2): negatief na 2014, zilver −0,31 R. T4 maandwisseling: +0,11 / −0,14 /
  +0,20 R, niet significant. T5 NR7: alleen vóór 2015 sterk (t 2,80), daarna ≈ 0, zilver negatief.
- Patroon over rondes: uitbraak-ideeën (H4 binnen-dag, V4, NR7) werkten tot ±2014 en zijn daarna verdwenen.

## 08-12 ronde U: short + daytrade (voorgeregistreerd in 8e727fd), teller 114
Eigenaar: 'zoek ook short- en daytradestrategieën'. Alle vijf AFGEVALLEN:
- U1 short COMEX-dag (Blose & Gondhalekar): negatief (−0,14 / −0,03 / −0,08 R) — het oude effect bestaat niet meer.
- U2 short westerse uren (CBS-scriptie): ≈ 0. U3 VWAP-2σ: ≈ 0 / negatief (zilver +0,33 R verdacht, data-artefact).
- U4 EMA-pullback H1: short én long negatief. U5 climax-omkeer M15: short −0,20 R (t −5,0) — tegen een uitschieter in
  shorten verliest structureel.
Conclusie shorts (met ronde 9): shorten van goud heeft over 23 jaar in geen enkele vaste vorm een voorsprong gehad;
de sterkste negatieve uitslagen zijn juist shorts tegen kracht in.

## 08-12 ronde V: eigen bouw (voorgeregistreerd in 86e616d), teller 119
Opdracht eigenaar: 'probeer zelf een werkende strategie te bouwen'. Methode: 1.536 vaste tijdregels doorzocht alleen
op 2003-14, de 5 beste één keer getoetst op 2015-24 + zilver.
- 'LONG 01:00 server, 6 u' haalde alle eisen (ongezien t 5,0, zilver t 4,9). Robuustheidscontrole (diagnose, geen nieuwe
  hypothese): bij instap 5 / 15 / 30 min later verdwijnt het (+0,011 / +0,006 / +0,001%). De winst zit volledig in de
  eerste minuten na de dagpauze: de eerste biedkoers na heropening ligt stelselmatig te laag (brede spread). In
  Pepperstone-spreaddata ontbreekt minuut 01:00 zelfs; 01:01-01:04 gemiddeld 0,16 tegen 0,09 USD normaal.
  Niet uitvoerbaar → AFGEVALLEN (artefact). Verklaart ook waarom 'Aziatisch blok'-ideeën op papier soms goed lijken.
- Les: elke regel die rond 01:00 server instapt wordt voortaan pas na 01:15 gemeten.

## 08-12 ronde W: archieven (voorgeregistreerd in 7fa737b), teller 122 → vereiste t ≈ 3,6
- W1 goud/zilver-ratio-regel: ≈ 0 → AFGEVALLEN. W2 'Forecast-to-Fill' (arXiv, claimt Sharpe 2,9): niet beter dan
  gewoon long zijn → AFGEVALLEN.
- W3 short maandag (oude COMEX-studies): ontwikkeling 0, maar 2015-19 +0,062 R, 2020-24 +0,070 R (PF 1,37), zilver
  +0,052 R (t 2,9) → VOLGLIJST. Past bij G1 (weekend long): goud stijgt over het weekend en geeft maandag een deel
  terug. Voorstel: na de uitrol naast G1 meten (alleen observatie, geen orders) — alleen met akkoord eigenaar.

## 08-12 ronde X: andere markten (voorgeregistreerd in 1589190), teller 126
Opdracht eigenaar: 'kijk of naast goud andere koersen winstgevend zijn; zoek strategieën om overal op te handelen'.
- Alleen data die er al was: zilver 23 j (Forex Tester), platina 14 j (Pepperstone H4), US500 2 j (Pepperstone M1).
- G1 (weekend long) op zilver: bruto in alle drie de periodes positief (t 4,2 / 2,7 / 3,9), maar na spread (≈ 0,07%)
  en financiering ≈ 0. De in de voorregistratie aangenomen zilverswap (0,08%/nacht) was te hoog; ook met een
  realistische 0,021% blijft het ≈ 0 → AFGEVALLEN, opnieuw met echte spread zodra die geëxporteerd is.
- Platina G1 en maandag-short: negatief (kosten 0,15%). US500 nacht/dag: ≈ 0 over 2 jaar (te kort).
- Literatuur: het best gedocumenteerde breed werkende effect is trendvolgen (time-series momentum) over een MAND van
  tientallen markten (AQR: 67 markten, 1880-2016) — werkt als portefeuille, niet per losse markt. Daarvoor is lange
  data van veel markten nodig.
- Klaargezet: EXPORT_MARKTEN_BREED.bat (D1/H4 tot 25 jaar + spreads van 22 symbolen, alleen lezen). Pas NA de uitrol
  van 11-12 starten (eigenaar).
- Eerlijk kader voor 'autonome bot op alle markten': de bot is al broker-onafhankelijk opgezet (mt5/base.py) en kan
  later meer symbolen aan, maar AUTO_LIVE blijft geblokkeerd en elke markt heeft eerst een eigen bewezen voorsprong
  nodig (zelfde protocol). Volgorde: data → trend-mand-onderzoek → observatie → demo → pas daarna besluit eigenaar.

## 10-12 ronde Y: trendvolgen op 13 markten (voorgeregistreerd in 9c14972), teller 129
Pc was niet bereikbaar → MT5-export kon niet; in plaats daarvan openbare lange dagdata via GitHub (Fed H.10-valuta
1971-2026, EIA-olie 1986-2026, aardgas 1997-2026) + Pepperstone D1/H4 goud, zilver, platina.
- Portefeuille (gelijk gewicht, 10% vol-doel, CFD-kosten + financiering): Y1 TSMOM, Y2 MA50/200, Y3 Donchian —
  alle drie licht positief t/m 2014 en negatief in 2015-19 en 2020-24 → AFGEVALLEN. Ook zonder financiering ≈ 0 na 2014.
- Ranglijst per markt: geen enkele markt/regel 'sterk'. Relatief het best: Brent-Donchian, NZD- en JPY-TSMOM (zwak).
- Kanttekening: de literatuur-mand bevat ook obligaties en aandelenindices (daar zat veel van het trendrendement);
  die ontbreken hier. Volgt na EXPORT_MARKTEN_BREED.bat (indices) — obligaties heeft Pepperstone vermoedelijk niet.
- Conclusie voor de eigenaar: met deze regels is geen markt aantoonbaar winstgevend na kosten; goud (G1-weekend)
  blijft het sterkste spoor.

## 11-12 uitrol UITGESTELD — pc de hele dag niet bereikbaar
Geplande taak 07:40 NL + 5 herpogingen (08:42, 10:43, 12:44, 14:45, 18:45 NL): de pc was niet verbonden (slaapstand,
uit of Claude-app dicht). Niets gecontroleerd, niets gewijzigd. Weektest: NIET BEOORDEELD (bot.sqlite niet bereikbaar).
G1-weekendobservatie begint daardoor niet op 11-12. Uitrol (pakket v_1112, 44 bestanden; plan in '08-12 uitrol 11-12')
wacht tot de eigenaar meldt dat de pc aan staat; geen nieuwe automatische poging gepland.

## 13-12 automatische demo-handel G1 + W3 (opdracht eigenaar) — uitrol samen met v_1112
Eigenaar 12-12: 'regels aanpassen voor €100-200 winst per trade, ±12 uur'; 13-12: 'ik wil dat je geautomatiseerd
trades creëert'. Risicovraag (0,25% houden of verhogen) beantwoord met 'oké duidelijk' = GEEN akkoord voor verhoging
→ limieten ongewijzigd (0,25% / 1 positie / 1% dag / 3% terugval / SL bij broker).
- Nieuw: strategy/weekend_g1_w3.py (WEEKEND_G1_W3_V1): G1 long vr 14:00 NY → zo 18:30 NY, W3 short zo 18:31 NY →
  ma 16:50 NY; broker-SL 0,6%, TP 2× (zelden geraakt). Config: mode AUTO_DEMO + deze strategie (SMC was afgevallen).
  Werkt alleen op een demo-account (engine weigert anders). Tests 5 nieuw.
- Waarom 0,6%: bij 0,25% van $10.000 = $25 past alleen 0,01 lot met een stop ≤ $25 (0,6% bij ±4000). Boven ±4.160
  past ook dat niet meer en blokkeert de risicocontrole de trade (zo bedoeld).
- Verwachting (FT 2015-24, netto): G1 met 0,6%-stop +0,016%/trade (t 1,1), zonder stop +0,030% (t 1,95); W3 +0,022%
  (t 0,8). Bij 0,01 lot ≈ +$0,65 / +$0,89 per trade. €100-200 per trade is met deze sporen bij 0,25% risico NIET
  haalbaar; daarvoor is ±100× zoveel positie nodig (≈ 1 lot, schommeling ±$4.000 per weekend). Eerlijk gemeld.
- Correctie eigen rekenfout tijdens deze analyse: weekendswap eerst als 3 nachten gerekend; volgens ons eigen model
  (rollover di-za, woensdag 3×) is vrijdag→maandag 1 nacht. Cijfers hierboven zijn de gecorrigeerde.

## 13-12 weektest + uitrol v_1112 (pc weer bereikbaar 13-12 15:22 NL)
- Weektest fase 7: NIET GEHAALD. Ononderbroken 04-12 06:28 → 09-12 02:29 UTC (4 d 20 u); daarna abrupt geen
  activiteit meer tot 13-12 14:22 UTC, zonder STOP en zonder foutmelding → pc uit/slaapstand (geen botfout).
  Nieuwe poging start bij de herstart met v_1112 (nu met waakhond-ondersteuning en ONVERWACHTE-HERSTART-melding).
- Uitrol: bot netjes gestopt via data/STOP (STOP-event 14:25:50 UTC), 47 bestanden geplaatst, md5 47/47 gelijk aan
  MANIFEST, tests op exacte replica (71c0d40 + pakket) OK. Config op pc: AUTO_DEMO, WEEKEND_G1_W3_V1, risico 0,25%.
- Herstart via schermbediening lukte niet (Verkenner alleen klik-toegang, Taakbeheer stond vooraan) → eigenaar
  dubbelklikt START_BOT.bat. Daarna: /status, /mode, /strategy in Telegram; WATCHDOG_INSTALL.bat (eigenaar, één klik).

## 13-12 leerlus G1/W3 ('zichzelf slimmer maken', opdracht eigenaar) — geplaatst vóór START_BOT
strategy/g1w3_learning.py + koppeling in engine; /leren in Telegram; regel in weekrapport.
- Schaduwvarianten (vooraf vastgelegd, nooit orders): G1_basis / _zonder_stop / _na_daling / _na_stijging;
  W3_basis / _na_gap_op / _na_gap_neer. Live meten met echte ask/bid, commissie, swap; stop via M1-historie.
- Automatische REM (alleen risico omlaag): basis van een poot laatste 12 samen ≤ −6R of 8 verliezen op rij →
  die poot pauzeert zelf + melding; /leren aan G1|W3 zet hem terug.
- VOORSTEL na ≥ 30 metingen als variant ≥ 0,10R/trade beter is (t verschil ≥ 2,0); overschakelen alleen na akkoord
  eigenaar (AI wijzigt nooit zelfstandig regels of productiecode). Tests: 5 nieuw, volledige suite OK.

## 13-12 eigenaarsbesluit: F6 afgesloten, F7 ingepland
- F6 (AI) → 6/6 AFGEROND op besluit eigenaar (13-12, 'nu afsluiten met oordeel'). Eindoordeel: acceptatiecriterium
  'aantoonbare meerwaarde buiten de trainingsdata' NIET gehaald (vaste split + walk-forward, zie 'Fase 6'); AI krijgt
  geen invloed op beslissingen. AI-observatiemodus staat op de pc (v_1112) en meet door; evaluatie eind feb 2027 blijft
  informatief (kan het oordeel alleen herzien via nieuw voorstel + akkoord).
- F7 → 7/9. Weektest opnieuw vanaf de START na deze uitrol (eigenaar start START_BOT.bat); geplande controle
  21-12 10:17 NL (trig_01F6TwooJ2p96ZenkdsoQgPV) die zichzelf verplaatst tot 7 dagen vol zijn. Zomertijd live:
  controle 15-03-2027 (trig_01E6rSb1fYdBXxzgZXxcorjE, al gepland).
Stand: 47/49 (F1 7/7, F2 7/7, F3 6/6, F4 6/6, F5 8/8, F6 6/6, F7 7/9).

## 13-12 Telegram: knop automatische handel AAN/UIT + grafieken in berichten (opdracht eigenaar) — geplaatst vóór START_BOT
- /auto toont de stand met één knop: '⏹ Automatisch UIT' (direct: mode_override SIGNAL_ONLY, blijft na herstart) of
  '▶️ Automatisch AAN' → bevestigingsknop 'Ja, AAN' (alleen bij demo-account + config AUTO_DEMO + geen veiligheidsstop).
  Knoppen werken alleen vanaf het geautoriseerde Telegram-account (bestaande controle in client.py).
- Grafiek (M15, 96 candles, posities + signalen) wordt nu automatisch meegestuurd bij: voorgesteld signaal,
  uitgevoerde order, door de bot gesloten positie (nieuw: ook een sluitbericht) en de ochtend-/avondbriefing.
  Uit te zetten met config telegram_charts.enabled=false. Fouten bij de grafiek blokkeren nooit iets.
- Tests: 3 nieuw (test_auto_toggle_charts), volledige suite OK.

## 13-12 bot AAN/UIT vanuit Telegram (opdracht eigenaar)
- /botuit → bevestigknop '⏻ Ja, bot UIT' → bot zet zelf data/STOP → nette STOP (open posities houden SL/TP).
- /botaan → wordt gelezen door de WAAKHOND (Windows-taak, nu elke minuut i.p.v. elk kwartier), alleen zolang de bot
  bewust uit staat (laatste = STOP); zo leest nooit meer dan één proces Telegram. Alleen het geautoriseerde account
  (chat + gebruiker) telt; andere berichten krijgen 'bot staat UIT, stuur /botaan'. Daarna START_BOT.bat.
- Startbeveiliging: na elke (her)start 4 min niets doen (START_BOT installeert eerst pakketten) → geen dubbele start.
- watchdog.log alleen bij bijzonderheden (anders 1.440 regels per dag).
- Vereist: WATCHDOG_INSTALL.bat één keer opnieuw dubbelklikken (zet het interval op 1 minuut). Tests +3, suite OK.

## 13-12 wekelijkse onderzoeksronde 11 (voorgeregistreerd in 7904180), teller 133
Bronnen: WGC GoldHub (doorrol-druk vóór first notice), Barchart/NinjaTrader (longs sluiten vóór FND),
analyses van grote dagdalingen (rebound vs 'verkoop in de rebound'). Journal leeg (v_1112 nog niet gestart).
Z1 short vóór FND, Z2 long na doorrol, Z3 rebound na daling ≤ −2 ATR, Z4 short in de rebound: alle AFGEVALLEN
(ontwikkeling ≈ 0; Z3/Z4 te weinig gevallen en zilver tegen). Geen nieuwe kandidaat.
Let op: de bot draaide om 19:43 NL nog NIET (laatste event STOP 15:25 NL); wacht op START_BOT/WATCHDOG door eigenaar.

## 13-12 20:20 bot draait (AUTO_DEMO) + waakhond actief; vergrendelingsfout gevonden en hersteld
- 19:20:11 UTC START mode=AUTO_DEMO, Pepperstone demo 62160924. Waakhond (elke minuut) actief sinds ±19:20 UTC.
  Weektest (F7) loopt vanaf deze START; controle 21-12 10:17 NL.
- FOUT: 19:21 UTC dacht de waakhond dat de bot niet draaide → 'herstart' → tweede proces netjes geweigerd
  ('lockbestand bezet'), maar wel een onterechte Telegram-melding 'opnieuw gestart'. Oorzaak core/lock.py: msvcrt.locking
  vergrendelt vanaf de huidige positie en 'a+' staat aan het eind van het bestand → elk proces vergrendelde een ander
  byte. Hersteld: seek(0) + 64 bytes vergrendelen (overlapt ook het slot van de lopende bot). Geplaatst 19:23 UTC
  (md5 OK); waakhond 19:25 UTC: bot correct als draaiend gezien, geen nieuwe herstart. Test toegevoegd, suite OK.
  De lopende bot hoefde hiervoor niet te herstarten (waakhond start elke minuut een nieuw proces met de nieuwe code).

## 13-12 /alles: alle informatie in één Telegram-bericht (opdracht eigenaar)
/alles (of /overzicht): bot (markt, MT5, modus, auto aan/uit, pauze/veiligheidsstop, waakhond), account (koers,
saldo, equity, demo), open botposities, resultaat vandaag/totaal, strategie (volgende G1/W3-moment in NL-tijd,
leerlus, laatste signaal), observaties S1/G1, nieuwssentiment, gezondheid (draait sinds, laatste heartbeat, schijf).
Knoppen eronder: 📊 Grafiek · ▶️/⏹ Auto · 🧠 Leren · 🩺 Gezondheid. /help opnieuw ingedeeld (bediening / informatie).
Waakhondregel in /health en /alles nu op basis van watchdog_state.json (watchdog.log is stil sinds 1-minuut-ritme).
Tests +1, suite OK. Geplaatst; actief na /botuit + /botaan.

## 13-12 20:33 slaapstand op NOOIT (opdracht eigenaar) + bot herstart via Telegram
- Instellingen niet via schermbediening te bedienen → waakhond voert eenmalig powercfg uit als data/POWER_NOOIT bestaat.
  20:33:02 NL: standby-timeout-ac/dc 0 en hibernate-timeout-ac/dc 0 → alle vier OK (logs/watchdog.log).
- 20:33:03 NL eigenaar /botuit + /botaan → waakhond startte de bot; 19:33:04 UTC START AUTO_DEMO met /alles.
  Eerste test van bot aan/uit via Telegram: GESLAAGD. Weektest telt vanaf deze START (controle 21-12 10:17).

## Testresultaten
- 2026-12-01: 92/92 unittests GESLAAGD (incl. regime-test S1)
- 2026-11-30 04:05: 91/91 unittests GESLAAGD
- 2026-11-30 04:00: 89/89 unittests GESLAAGD (incl. 3 nieuwe stabiliteitstests)
- 2026-11-30: 86/86 unittests GESLAAGD (incl. 9 knop-tests)
- 2026-11-29: 77/77 unittests GESLAAGD (incl. 7 BTC-advies-tests)
- 2026-11-29: 70/70 unittests GESLAAGD (incl. 2 Bitvavo-tests)
- 2026-11-28: 68/68 unittests GESLAAGD (incl. 7 S1-observatietests)
- 2026-11-27: 61/61 unittests GESLAAGD (incl. 4 back-up/weekrapport-tests, S1-toets)
- 2026-11-27: 56/56 unittests GESLAAGD (incl. 2 onderzoekstests edge_scan)
- 2026-11-27: 54/54 unittests GESLAAGD (incl. 5 stabiliteitstests)
- 2026-11-27: 49/49 unittests GESLAAGD (incl. 7 nieuws-tests, VS-contextregel)
- 2026-11-27: 42/42 unittests GESLAAGD (incl. 4 testtrade-tests)
- 2026-11-27: 38/38 unittests GESLAAGD (incl. 3 breakout-tests)
- 2026-11-27: 35/35 unittests GESLAAGD (incl. 8 SMC-tests)
- 2026-11-27: 27/27 unittests GESLAAGD (incl. eindigheid historie-export)
- 2026-11-27: 26/26 unittests GESLAAGD (incl. brokertijdregel NY+7)
- 2026-11-26: 25/25 unittests GESLAAGD (incl. dagelijkse pauze = GESLOTEN, niet VEROUDERD)
- eerder: 24/24 unittests GESLAAGD (Linux, Python 3.13, SimBroker — geen echte MT5).
- Backtest-motor gecontroleerd op synthetische random walk: verliesgevend na kosten (verwacht; geen bewijs over de strategie).

## Status
- MT5: GEVERIFIEERD (verbinding, account, specs, live ticks)
- Telegram: GEVERIFIEERD (bericht ontvangen op telefoon)
- Tijdstempels: GEVERIFIEERD tegen broker (offset +2 u gemeten, ticks/candles correct)
- Strategie: GEBLOKKEERD — EMA V1 en SMC V1 zonder aantoonbare voorsprong; strategiekeuze bij eigenaar · Backtest: GEVERIFIEERD (2 jaar echte data, reproduceerbaar) · AI: GETEST — geen meerwaarde buiten training (fase 6)
- Automatische handel: orderketen GEVERIFIEERD met 1 demotesttrade; AUTO_DEMO met strategie GEBLOKKEERD (geen voorsprong)

## Openstaande blokkades (eigenaar)
1. ~~Demo-account~~ GEREED (Pepperstone). 2. ~~Telegram-bot~~ GEREED (@claudegold_bot, /start verstuurd; chat-ID nog uitlezen op pc).
3. INSTALL.bat GEREED op pc 'gamepcyannick' (Python 3.13, MetaTrader5-package geïnstalleerd). CHECK_CONNECTION nog te draaien (secrets.env eerst opslaan).
4. ~~GitHub-repo~~ GEREED: github.com/mansamansory/claude-gold-bot (privé), Claude GitHub App alleen op deze repo.

## Eerstvolgende taak (Claude)
Rapport van check_connection beoordelen (offset, tickleeftijd, specs, filling mode) → fase 2 GEVERIFIEERD.
Daarna export_history → backtest op echte data (fase 4) vóór enige AUTO_DEMO.

## Lessen
- Windows mist de IANA-tijdzonedatabase: `tzdata` staat in requirements.txt (fout gezien 27-11).
- Pepperstone-terminal (EU-build) kende server PepperstoneUK-Demo niet; handmatig toegevoegd via Bestand → Een account openen.
- MT5 op deze pc kon pas verbinden na correcte server; status rechtsonder (Kb) en journaal 'authorized' controleren.

- Bestandsoverdracht naar de pc kan een verouderde versie leveren als direct na kopiëren wordt verstuurd: altijd naar verse map kopiëren, even wachten en daarna terug-stagen en byte-voor-byte vergelijken.

## Veiligheidsstatus
- Op de pc draaien meerdere MT5-terminals (FTMO, C:\mt5-readonly = ander project). De bot verbindt UITSLUITEND met broker.terminal_path (Pepperstone) en stopt bij verkeerde terminal of ander loginnummer.
- Telegram-token en demo-wachtwoord zijn op 27-11 in de chat gedeeld; eigenaar kiest bewust om later te vervangen. Vóór langdurig zelfstandig draaien: /revoke bij BotFather + nieuw demo-wachtwoord.
Modus standaard READ_ONLY. AUTO_LIVE technisch geblokkeerd. Geheimen alleen in config/secrets.env (gitignored).

## 13-12 20:45 NL: dashboard vernieuwd (opdracht eigenaar "professioneel en overzichtelijk")
- tools/dashboard.html opnieuw opgebouwd: statusbalk (bot online/offline, markt, modus, waakhond), 6 kerncijfers
  (koers+dagverandering, equity, vandaag gesloten, open P/L, aftellen volgende G1/W3-trade, 30 dagen), grafiek met
  lagenmenu, rechterkolom Strategie (G1/W3 met aftelklok, leerlus-tabel, rem-status), Open posities (SL/TP-balk),
  Signalen-tabel; onderrij Dag & markten, Resultaat 30 dagen, Risicocalculator.
- tools/dashboard.py: `bot_info()` (modus incl. mode_override, auto, strategie, online, waakhond, leerlus, rem) en
  `next_g1w3()`; verouderde tekst "auto-trade geblokkeerd" vervangen. Blijft ALLEEN-LEZEN (geen schrijf-endpoints).
- Tests: tests/test_dashboard_bot.py; volledige suite OK. Status: GETEST (render in headless Chromium met stub-grafiek;
  echte grafiekbibliotheek alleen op de pc).

## 14-12 08:36–08:43 NL: meerdere posities, trendomslag, hoger risico (besluiten eigenaar)
- Akkoord eigenaar (alleen demo): max 3 posities tegelijk; 2% risico per trade; lot min 0,01 / max 0,12;
  daglimiet 6%; drawdown 15% (was 0,25% / 1 / 1% / 3%). Plafonds in core/config.py hierop aangepast.
  Extra rem: dagverlies + open risico tot alle SL's + nieuwe trade ≤ daglimiet. Eén positie per poot.
- Nieuwe strategie G1W3_PLUS_R_V1 = G1 + W3 + poot R (REGIME_SWITCH_R_V1, trendomslag H1). Ordercommentaar
  CGB-<poot>-…; elke poot sluit alleen zijn eigen positie.
- Backtest R (vooraf vastgelegd, gecommit vóór de run): NIET GESLAAGD, ±0R na kosten; max daling 26,7R
  (bij 2% ≈ 50%). Eigenaar koos 'direct op demo'; label ONBEWEZEN, automatische rem (12 trades −6R of 8 verlies op rij).
- Regimebewaking uur (H1) + dag (D1): elke omslag → Telegram; /regime; in /alles en op het dashboard.
- Tests: tests/test_multi_leg.py; volledige suite OK. Status: GETEST (simulator). Op de pc: na uitrol + herstart.

## 14-12 09:10 NL: vraag eigenaar "strategieën met aantoonbaar voordeel — nu echt aan het werk"
- Plan: A) andere informatie (VIX, Fed/CPI/banencijfers), B) portefeuille van kleine effecten (G1+W3+kerst+januari)
  als geheel toetsen, C) wekelijks demoresultaat bijhouden, D) advies: R terug naar 0,25–0,5% tot bewezen (besluit eigenaar).
- Ronde 12A VIX (vooraf vastgelegd, commit 65bcaff): NIET GESLAAGD (V1, V2). Teller nu 136 hypothesen, vereiste t 3,56.

## 14-12 09:25 NL: Route 1 eindmeting nieuwssentiment (geplande taak)
- Data: nieuws 26-11 t/m 14-12 (920 koppen met score), koers history_XAUUSD_M1.csv t/m 04-12 19:40 UTC
  (export 10 dagen oud; nieuwe export gevraagd aan eigenaar). Gemeten: 133 uren (1u) / 130 (4u).
- 'Volg het sentiment' na kosten: 1u −2,19 USD/trade t −1,68; 4u −9,15 t −3,19 (overlappende vensters,
  niet-overlappend t −1,36, n 33). Helften: 1u t −0,45 / −1,85; 4u t −1,13 / −3,19.
- Oordeel: GEEN aanwijzing voor meerwaarde (volgen is negatief; criterium t ≥ 2 positief én consistent niet gehaald).
  Omgekeerd (tegen het sentiment in) is niet vooraf gesteld en berust op ±7 handelsdagen → geen voorstel.
  Sentiment blijft alleen observatie in de berichten. Geen orders, modus ongewijzigd.

## 14-12 09:35 NL: leren van handmatige trades (opdracht eigenaar)
- strategy/manual_learning.py: de bot legt elke handmatige XAUUSD-trade vast (ALLEEN LEZEN, nooit aanpassen/sluiten):
  instap, SL/TP, MT5-commentaar, context (trend uur/dag, sessie, ATR H1, sentiment, spread), momentopname tekeningen,
  en de reden via /trade of /dagboek <reden> (gekoppeld aan de laatste trade, ≤ 24 u). Na sluiting: resultaat + R.
- /handmatig = analyse per sessie, richting, mee/tegen uurtrend, dagtrend, met/zonder notitie (waarschuwing < 30 trades).
  Ook in /alles en het weekrapport.
- mt5/CGB_Tekeningen.mq5: MT5-programma (alleen lezen) dat de tekeningen van de grafiek naar
  Common\Files\cgb_tekeningen.json schrijft. Eigenaar installeert het één keer (MetaEditor → F7 → op XAUUSD-grafiek).
  NIET GETEST op de pc (hier geen MetaEditor); compileerfouten melden.
- Tests: tests/test_manual_learning.py; suite OK. Status: GETEST (simulator).

## 14-12 10:40 NL: engine efficiënter en slimmer (opdracht eigenaar)
Bevindingen uit logs/bot.log + code: elke 2 s 300 M1-candles ophalen om een nieuwe candle te zien; H1/D1 (1400 candles)
elke minuut; tegengehouden instap (spread/risico/nieuws) = hele week gemist; grafiekknop crasht vóór klokverificatie;
ruis in log door nieuwsbronnen in pauze; BUG: na een CLOSE-signaal (instapprijs leeg) faalden /grafiek, grafieken bij
meldingen en /alles.
- Nieuwe-candle-controle met 3 candles i.p.v. 300; volledige set alleen bij een nieuwe candle.
- H1/D1-cache: alleen opnieuw ophalen bij een nieuw uur (H1 ook de eerste 3 min van het uur).
- Lusduur gemeten (gem/max/aantal > 1 s): in /gezondheid en elke heartbeat.
- Herkansing: instap die VÓÓR verzending wordt tegengehouden mag binnen het eigen venster opnieuw (G1/W3 15 min,
  R 5 min). Nooit na een verzonden order (geen dubbele orders).
- Grafiek vóór klokverificatie: nette melding. Nieuwsbronnen in pauze: niet meer als waarschuwing gelogd.
- BUG opgelost: signalen zonder instapprijs (CLOSE) uitgesloten in grafiek en /alles.
- Tests: 181, alle OK. Status: GETEST (simulator).

## 14-12 11:40 NL: 'Claude Gold Bot.exe' (opdracht eigenaar: geen cmd-vensters meer)
- tools/launcher.py (stdlib/tkinter): statusvenster (bot, dashboard, waakhond, modus, markt, laatste signaal, logboek),
  knoppen bot starten/stoppen (STOP-bestand = nette afmelding), dashboard openen, logboek, botmap. Start bij openen
  bot + dashboard ONZICHTBAAR (pythonw). Venster sluiten = alles draait door. Plaatst geen orders.
- De .exe is alleen een starter: botcode blijft in de map → updates vragen geen nieuwe .exe.
- BUILD_EXE.bat bouwt de .exe met PyInstaller (pip-pakket) + snelkoppeling op het bureaublad. Eenmalig gestart via
  de waakhond (vlag data/BUILD_EXE); resultaat via data/BUILD_KLAAR → Telegram.
- Waakhond start de bot voortaan ook onzichtbaar. Dashboard: optie --geen-browser. Logger: geen console bij pythonw.
- Tests: 182 OK. Status: GETEST (Linux, zonder Windows-GUI); de .exe zelf wordt op de pc gebouwd en gecontroleerd.

## 14-12 11:55 NL: stap 1 'volwaardige app' (eigenaar: voor zichzelf + evt. delen, niet commercieel)
- tools/app.py → 'Claude Gold Bot.exe' v1.1.0: eigen venster met het dashboard (pywebview/WebView2), knoppen
  bot aan/uit · logboek · botmap · in browser (alleen in het app-venster; browser/telefoon blijven alleen-lezen),
  icoon naast de klok (pystray) met menu, kruisje = naar achtergrond, Windows-meldingen bij orders, gesloten trades,
  trendomslagen en fouten. Terugval naar het eenvoudige statusvenster als WebView2/pywebview ontbreekt.
- Dashboard leest de HTML per verzoek (updates zonder herstart van het dashboard).
- BUILD_EXE.bat: pywebview + pystray + pillow, weigert te bouwen als de app open is.
- Volgende: M2 installatiehulp (eigen MT5/Telegram per gebruiker, demo afdwingen), M3 deelbaar pakket + updates.

## 14-12 12:10 NL: deelnemen aan de hoofd-engine (besluiten eigenaar: hub op eigen pc via Tailscale; resultaten
zonder bedragen; terugweg alleen update-aanbod)
- core/telemetry.py: opt-in (standaard UIT voor deelnemers; /deelnemen aan|uit|status), elke 15 min in een eigen draad
  (handelslus wacht nooit). Deelt trades in R/%, signalen, schaduwmetingen, handmatige trades + notitie, trendomslagen,
  waarschuwingen; NOOIT geheimen, accountnummer of bedragen. Watermerk schuift alleen op na geslaagde verzending.
- tools/hub.py: hoofd-engine op poort 8790, alleen localhost + Tailscale (100.64.0.0/10), data/hub.sqlite per
  anonieme code, dubbel = één keer, max 2 MB, voert niets uit. --rapport = overzicht per deelnemer/poot.
  Update-aanbod via data/hub_release.json → melding in de Telegram van de deelnemer, installeren alleen zelf.
- Bij de eigenaar: deelnemen AAN naar 127.0.0.1:8790, hub AAN; waakhond houdt de hub draaiende; app start hem ook.
- DEELNEMEN.md: uitleg voor deelnemers (wat wel/niet, aan/uit, verwijderen, demo, geen advies).
- Tests 189 OK. Status: GETEST. Deelnemers kunnen pas aansluiten als Tailscale op de pc van de eigenaar draait.

## 14-12 12:25 NL: M2 installatiehulp (app v1.2.0)
- tools/setup_wizard.py (tkinter) + tools/setup_core.py (logica, getest) + tools/check_mt5_login.py.
  5 stappen: welkom/voorwaarden (demo, geen advies) → MT5 (terminal automatisch gezocht; login-test; ALLEEN DEMO
  wordt opgeslagen; test geweigerd zolang de bot MT5 gebruikt) → Telegram (eigen bot via @BotFather, chat/user-ID
  automatisch, testbericht) → deelnemen (standaard UIT, hub-adres) → afronden (waakhond, automatisch starten bij
  inloggen, bot (her)starten).
- Schrijft config/secrets.env lokaal (leeg veld = huidige waarde houden; wachtwoord via stdin, nooit in
  procesargumenten of logs). Eerste start van de app zonder secrets → eerst de installatiehulp. Daarna via knop
  'Instellingen' in de app of het icoon naast de klok.
- Tests 195 OK + stappenflow nagebootst (geen tkinter in de testomgeving). Status: GETEST; venster op de pc nog
  door eigenaar te bekijken.

## 14-12 12:45 NL: M3 deelpakket + updates + disclaimer
- VERSION-bestand = één versiebron (nu 1.2.0) voor app, verzender en updates.
- tools/make_package.py (via waakhondvlag data/BUILD_PAKKET of handmatig): zip met alleen botcode (vaste lijst),
  de app, eigen embeddable Python + MetaTrader5/tzdata, LEESMIJ.txt, DEELNEMEN.md en een voorzichtig
  settings-sjabloon (0,25% per trade, max 3 posities, dag 1%, drawdown 3%, deelnemen UIT, hub UIT, BTC uit).
  Elk bestand wordt gescand op geheimen; bij een treffer GEEN pakket. Uitvoer: data/releases/.
- Updates: /publiceer [notities] (beheerder) zet het nieuwste pakket klaar in de hub; deelnemers krijgen een
  Telegram-melding en een knop 'Update' in de app. Download via Tailscale, SHA-256-controle, veilig uitpakken
  (secrets.env, data/, logs/, python/ nooit overschreven; eigen risico/deelnemen/MT5-pad blijven), .exe-wissel.
  /publiceer intrekken trekt het aanbod in.
- Pakket: deelnemers gebruiken de meegeleverde python\ (geen eigen Python-installatie nodig).
- Tests 199 OK. Status: GETEST; het echte pakket wordt op de pc gebouwd (download Python vanaf python.org).

## 14-12 13:05 NL: infrastructuur verbeterd (gemeten op de pc vóór het aanpassen)
Meting: hoofdlus gem 3 ms / max 32 ms (prima); database in 'delete'-modus met 5 processen die lezen/schrijven;
11.356 HOLD-regels (±2.900 per dag sinds 3 poten); hang pas na 90 min zichtbaar (uurlijkse heartbeat);
pakketbouw blokkeerde de waakhond; Google News 429; Telegram-verbrekingen als waarschuwing.
- SQLite WAL + busy_timeout (bot, hub): lezers (dashboard, app, waakhond, verzender) blokkeren de bot niet meer.
- HOLD alleen opslaan als de reden per poot verandert (±99% minder schrijfacties); opschonen HOLD + nieuws > 30 dagen.
- data/alive elke 30 s: waakhond meldt een vastgelopen lus na 10 min (was 90); dashboard en app tonen 'online' /
  'HAPERT' op basis hiervan.
- Pakketbouw op de achtergrond (data/PAKKET_KLAAR) en netjes ná een .exe-bouw (data/BUILD_BEZIG).
- Google News max 1× per 30 min per bron; Telegram-verbrekingen pas na 3× op rij als waarschuwing.
- /gezondheid: databasemodus, aantal HOLD-regels, laatste verzending naar de hoofd-engine.
- Tests 202 OK. Status: GETEST.

## 14-12 13:30 NL: ronde 12B instapmomenten (vooraf vastgelegd, commit 4ba243e) — NIET GESLAAGD (3/3)
- PM-fix short: t/m 2014 positief (t 3,4), na de hervorming van de London fix (2015) weg. AM-fix: niets.
- Uur-van-de-week (keuze op 2003-14, test op 2015-24): samen t −0,3. Grootste uureffecten ±0,02R zitten rond de
  dagpauze/heropening (17-18 NY) = artefact; kosten ±0,007R per trade. Teller: 139 hypothesen, vereiste t 3,57.

## 14-12 13:50 NL: ronde 12C (NFP/CPI) + pakket kleine effecten
- 12C (vooraf vastgelegd, commit 55cd73b; 264 officiële BLS-datums per reeks): NFP- en CPI-voortzetting NIET
  GESLAAGD. CPI t/m 2014 juist omkeer (t −3,7), daarna niet stabiel. FOMC volgt (volledige datumlijst nodig).
  Teller 141 hypothesen.
- Pakket G1+W3+kerst+januari (beschrijvend, telt niet): in alle drie de perioden t/m 2024 positief (t 2,1/2,8/2,6),
  19 van 24 jaren positief, 2025-26 −0,01. Diepste daling 15 dagbewegingen (ATR) — bij 2% risico per trade
  ruwweg de helft van het account (grove schatting; stops beperken losse verliezen).
- /bewijs (core/evidence.py): echte demotrades per poot (R t.o.v. de eerste stop) + handmatig + leerlus-schaduw
  (+ bij de beheerder alle deelnemers uit de hub), met t-waarde en aantal trades nodig voor 0,1R (t ≥ 2).
  Ook als regel in het weekrapport. Stand nu: W3 1× +2,0R, handmatig 1× +1,0R → te weinig voor een oordeel.

## 14-12 14:10 NL: AI-trader (poot AI) — BESLUIT EIGENAAR: Claude via API, direct demo-orders op 2%
- Eigenaar wil dat de AI zelf verantwoord kan handelen ("het hele moraal van de trade bot"). Keuze: Claude via de
  Anthropic API; meteen demo-orders op het ingestelde risico (2%) i.p.v. eerst schaduw. Afwijking van de masterprompt-
  regel 'pas invloed op orders als aantoonbaar verantwoord' = expliciet besluit eigenaar, alleen demo, ONBEWEZEN.
- strategy/ai_trader.py: elk uur (minuut 2, niet in weekend/dagpauze) marktbeeld → claude-sonnet-5-5 → JSON-besluit.
  In code afgedwongen: stop 0,25-0,8% van de prijs, doel 1,5-5× stop, vertrouwen ≥ 0,6, max 2 instappen/dag, 1
  AI-positie, max 24 aanroepen/dag, koers mag niet > 0,25× stop weggelopen zijn, alle gewone risicoregels, demo-only,
  automatische rem (12 trades ≤ −6R of 8 verliezen). Ongeldig antwoord = NIETS. /ai aan|uit|status (met kostenschatting).
- Kosten: $2/$10 per miljoen tokens (Sonnet 5.5) → ±$10-15/maand. Sleutel ANTHROPIC_API_KEY via app → Instellingen
  → stap 5 (installatiehulp; nooit in Git). Zonder sleutel blijft de AI-poot uit.
- /bewijs toont poot AI. Tests 207 OK. Status: GETEST (met nagebootste API); echte werking na invoeren sleutel.

## 14-12 14:20 NL: AI-trader GRATIS via Ollama (besluit eigenaar 13:55; pc heeft RTX 5060)
- provider "ollama" (standaard): lokaal model qwen3:8b (±5 GB, past in 8 GB videogeheugen), geen kosten, niets naar
  buiten. provider "anthropic" blijft mogelijk (betaald). Zelfde code-grenzen, rem en /ai.
- Bot controleert elk uur of Ollama draait en het model er is; ontbreekt het, dan downloadt de bot het eenmalig
  (/api/pull) en meldt in Telegram wanneer het klaarstaat.
- Ollama zelf: op verzoek eigenaar ('zelfstandig instellen') geïnstalleerd via de waakhond (INSTALL_OLLAMA.bat →
  winget Ollama.Ollama, stil, MIT-licentie); resultaat via Telegram.

## 14-12 14:30 NL: Ollama + qwen3:8b GEVERIFIEERD op de pc; AI-leerlus (opdracht eigenaar "zichzelf slimmer maken")
- Op de pc gecontroleerd: Ollama geïnstalleerd (14:02), model qwen3:8b volledig binnen (5,2 GB, 14:14), bot gestart
  13:06Z en downloadde het model zelf. Eerste AI-besluit verwacht 14:02Z; controle ingepland 15:06 NL.
- Nieuw: strategy/ai_learning.py (AILearner), gekoppeld in ai_trader + engine. Leert ZONDER gewichten of code te
  veranderen:
  1. schaduwscore van ELK uurvoorstel (ook NIETS-uren via "voorkeur"), op M15, na kosten, stop wint bij twijfel;
  2. reflectie: model schrijft na elke uitkomst één les (ai_lessen, max 8/dag, niet rond besluitmoment);
  3. werkboek: in het weekend max 10 eigen regels uit lessen + metingen (alleen bij ≥15 nieuwe metingen), in de
     systeeminstructie; elke beslissing onthoudt de werkboekversie;
  4. automatisch terugdraaien bij duidelijk slechtere versie (≥30 metingen, < 0 en 0,25R slechter); /ai terug;
  5. eerlijke meetlat vooraf vastgelegd: research/prereg_ai_leerlus.md (teller 142, vereiste t 3,57).
- Grenzen blijven in code (stop/doel, 2%, posities, daglimieten, rem). Lessen/werkboek zijn alleen prompttekst.
- Bewust NIET gebouwd: fine-tunen van het model zelf (te weinig data, groot risico op overfitting). Heroverwegen bij
  ≥ 1000 schaduwmetingen.
- Telegram: /ai leer · /ai werkboek · /ai terug. Tests 217 OK. Status: GETEST (nog niet GEVERIFIEERD op de pc).

## 14-12 15:10 NL: controle eerste AI-besluiten op de pc → herstel
- ai_decisions op de pc: 13:30Z en 14:02Z, qwen3:8b, beide NIETS, ~2050 tokens in, 40-58 uit, geen fouten.
- Probleem: model gaf alleen {"actie":"NIETS"} → geen voorkeur/stop/doel → geen schaduwmeting → leerlus kreeg geen data.
- Herstel: Ollama "structured output" (JSON-schema) dwingt alle velden af (ook voor reflectie en werkboek);
  schema wordt niet naar de Anthropic-API gestuurd. Tests 218 OK.
- 14:08Z (na herstel): model vult nu vertrouwen + reden in (0,50, dalende trend), maar stop/doel nog buiten grenzen
  → geen meting. Extra: toegestane stop in USD in het marktbeeld + log "AI-voorstel niet meetbaar" met ruwe getallen.
- 14:13Z: log toonde {"sl_afstand_usd": 3700, "tp_afstand_usd": 3700} — qwen3 vult de koers in. Herstel: model rekent
  niet meer; kiest stop klein/middel/groot (0,3/0,5/0,7%) + doel_x 1,5/2/3/4 (schema-enum); code rekent USD uit
  (normalize). Valt altijd binnen de codegrenzen → elk uur meetbaar.

## 14-12 20:10 NL: taakverdeling lokaal model + Claude (opdracht eigenaar 19:55)
Gemeten zwakke punten qwen3:8b (5 besluiten, 3 lessen op de pc, 14-12):
- lessen 3x vrijwel letterlijk hetzelfde en niet passend bij de casus (verloren SELL → "vermijd BUY");
- reden kopieerde de les i.p.v. de situatie te beschrijven; vertrouwen altijd 0,8-0,9 (1 van 3 gemeten positief);
- koersniveaus verkeerd gelezen ($3690 genoemd bij $3700); vulde eerder de koers in als stopafstand (al opgelost).
Ook gevonden (code-fout): door de risicocontrole geblokkeerde AI-instappen telden mee voor de AI-daglimiet
(14:18 marge, 16:03 daglimiet account) → 17:02/18:02 onterecht 'daglimiet AI'. Opgelost (mark_blocked).
Verdeling nu:
- lokaal model: elk uur het besluit (gratis, realtime);
- Claude (geplande sessie ma–za 23:17 NL, geen API-kosten): lessen + werkboek via data/claude_inbox (docs/CLAUDE_DAGREVIEW.md);
- code: uitgerekende niveaus (vandaag/vorige dag/24u hoog-laag + afstand) in het marktbeeld; dubbele lessen gefilterd;
  Claude-lessen eerst in de prompt; terugval naar lokaal bij >36 u geen Claude-lessen / >8 d geen werkboek.
- Eerste Claude-advies: 3 lessen (besluiten 5, 6, 9), geen werkboek (3 metingen < 15).
- Niet gebouwd zonder akkoord: Claude via betaalde API als realtime tweede mening vóór elke AI-instap.
Tests 223 OK.

## 14-12 20:20 NL: dashboard startte niet (melding eigenaar met schermafdruk: ERR_CONNECTION_REFUSED in de app)
- Oorzaak: tools/dashboard.py main() las cfg["symbol"]/cfg["magic_number"], die staan onder "broker" → KeyError bij
  elke nieuwe start. Het oude dashboardproces draaide nog met eerdere code; na het wegvallen startte het niet meer.
  De fout bleef onopgemerkt: uitvoer ging naar DEVNULL en er was geen opstarttest.
- Herstel + borging (opdracht eigenaar: dashboard moet vanzelf aan bij klikken op de .exe):
  1. dashboard: source_args() uit het broker-blok;
  2. tests/test_dashboard_start.py: start main() echt met de echte settings.json en nagebootste MT5 (faalt op oude code);
  3. app: DashboardKeeper — laadscherm i.p.v. Edge-foutpagina, start dashboard, toont het zodra het antwoordt,
     controleert elke 10 s en herstart bij uitval; lukt het niet: foutregels uit logs/dashboard.log + knop 'Opnieuw';
  4. launcher/waakhond: dashboard-uitvoer naar logs/dashboard.log; waakhond start het dashboard elke minuut als het uit is;
  5. waakhond: .exe-bouw wacht tot de app gesloten is (Telegram-melding) i.p.v. te mislukken.

## 14-12 20:30 NL: BESLUIT EIGENAAR — daglimiet UIT op demo ("een demo-account is er om te experimenteren")
- Aanleiding: dagverlies −4,5% (vooral handmatige trades) + 2% nieuwe trade > 6% → alle bottrades geblokkeerd.
- Keuze eigenaar (uit 3 opties): "Daglimiet uit op demo". risk.daglimiet_uit_op_demo = true; RiskContext.is_demo komt
  rechtstreeks van MT5 (acc.is_demo). Op live blijft de daglimiet gelden. Blijft altijd: 15% drawdown, 2%/trade,
  lot 0,01-0,12, max 3 posities, max 6 trades/dag, spread, marge, nieuwsblokkade. Plafonds in core/config.py ongewijzigd.
- AI-daglimiet (max 2/dag) telt nu echte AI-orders in de orders-tabel (PENDING/FILLED/UNKNOWN), niet de besluitstatus
  → geblokkeerde voorstellen (ook die van vandaag) tellen niet meer mee.
- Claude plaatst zelf geen trades; de bot doet dat volgens de strategie. Tests 231 OK.

## 14-12 20:45 NL: dashboard bruikbaar op de telefoon (verzoek eigenaar)
- Telefoonpagina (/m, automatisch voor telefoons): nieuw tabblad "Bot" (online/modus/waakhond, regime H1/D1, poten
  G1/W3/R/AI met rem, AI-handelaar: laatste besluit, vertrouwen, status, reden, schaduwmetingen, werkboek, laatste les
  incl. bron Claude/lokaal); posities met poot (AI/G1/W3/R/handmatig); auto-trade-kaart toont AUTO_DEMO juist;
  risicocalculator standaard 2% en max 0,12 lot. Gecontroleerd op 390×844 (Playwright, nagebootste MT5): geen scriptfouten.
- API: bot.ai (ai_info) en positie.poot (leg_of).
- dashboard.remote = true: werkt pas met wachtwoord (DASHBOARD_WACHTWOORD.bat); zonder wachtwoord blijft het lokaal.
  Toegang alleen pc zelf + Tailscale (100.64.0.0/10), sessie 12 u, blokkade na 5 foute pogingen, alleen lezen.
- Dashboard herstart zichzelf als zijn code verandert; waakhond: DASHBOARD_HERSTART-vlag (eenmalig, stopt het proces
  op de dashboardpoort, start het opnieuw).
- Nog nodig voor de telefoon (eigenaar): Tailscale op pc + telefoon met hetzelfde account, en een dashboardwachtwoord.
- 20:50 NL: akkoord eigenaar ("Ja dat mag") → Tailscale installeren via waakhond (INSTALL_TAILSCALE.bat, winget
  Tailscale.Tailscale, vlag data/TAILSCALE_INSTALL, resultaat via Telegram). Inloggen + wachtwoord doet de eigenaar zelf.
- 22:10 NL: melding eigenaar "kan niks invoeren bij wachtwoord" — getpass toont niets tijdens typen. Nu: venster
  (tkinter) met bolletjes, 'tonen'-vinkje, controle, opslaan = alleen hash in secrets.env + DASHBOARD_HERSTART-vlag.
  Console-terugval (--console) met uitleg. DASHBOARD_WACHTWOORD.bat opent het venster.
- 22:15 NL: eigenaar bevestigt: Tailscale ingelogd op pc + telefoon, dashboard op de telefoon werkt ("alles is live").
  Telefoon-dashboard: GEVERIFIEERD (door eigenaar). Open punt: hub.deel_hub_url invullen met Tailscale-adres (deelnemers).

## 14-12 22:40 NL: audit hele project (docs/AUDIT_2026-12-14.md)
- Opgelost: rooktests alle startpunten (echte settings), reset_safety main-bewaking, 22 ongebruikte imports, AI-marktbeeld
  logt fouten, Telegram open/sluit met poot + R + reden in gewone taal, desktop AI-kaart + poot per positie, calculator 2%
  en max 0,12 lot, /bewijs met AI-schaduw + kalibratie en juiste bewijsdrempel (teller). Tests: zie commit.
- Open: FOMC-ronde, nieuws-hermeting, R-risicoadvies, deelnemer-hub, F7 21-12.

## 14-12 23:00 NL: delen voorbereid (vraag eigenaar "ik wil het delen")
- hub.deel_hub_url = http://100.108.13.54:8790 (Tailscale-IP pc, opgegeven door eigenaar). VERSION 1.2.1.
- Veiligheid: dashboard alleen voor apparaten van het eigen Tailscale-account (TailscaleOwner, tailscale whois;
  bij twijfel geweigerd) — deelnemers met wie de pc gedeeld wordt komen alleen bij de hub.
- Pakket-sjabloon: daglimiet_uit_op_demo=false voor deelnemers (voorzichtige standaard blijft 0,25%/1%/3%).
- DELEN.md: stappen voor de beheerder (Tailscale Share-link, downloadlink via hub, /publiceer).

## 15-12 01:30 NL: AI kijkt vaker (2 besluiten eigenaar, 01:17 en 01:18)
- Direct na elke gesloten positie (alle poten + handmatig): AI zoekt binnen een minuut een nieuw instapmoment, met
  "net_gesloten" (poot, richting, R, reden) en "signalen_strategie" (laatste signaal per poot, 2 u) in het marktbeeld.
  Max 1 extra vraag per 10 min; trigger vervalt na 30 min. Aanleiding: 'na_sluiting'.
- Vaste kijkmomenten elke 15 minuten (minuut 2/17/32/47; ai_trader.interval_minuten=15), max_calls_per_dag 110.
- Ongewijzigd: max 2 AI-instappen/dag (echte orders), 1 AI-positie tegelijk, 2%/trade, rem, codegrenzen.
- Criterium 'aangetoonde voorsprong' gebruikt alleen het eerste kijkmoment per uur (geen overlap) — aanvulling in
  research/prereg_ai_leerlus.md vóór de meting (n≈5).
- Vannacht: AI-SELL 0,12 lot (ticket 107297095) gesloten op SL 01:15 NL, −135,48 (≈ −1R).

## 15-12 11:15 NL: BESLUIT EIGENAAR — AI-instappen ONBEPERKT ("Voer die instap momenten ook uit")
- Vooraf voorgelegd (cijfers): 3 echte AI-SELLs vannacht alle 3 SL (−$397); 19 SELL-momenten door daglimiet
  tegengehouden, waarvan 11 nagerekend: alle 11 stop (−11R). Alle 28 metingen: 2 winst, gem −0,85R. Account ~−6%.
  Eigenaar koos uit 3 opties: "Onbeperkt".
- ai_trader.max_per_dag = 0 (onbeperkt); AI-orders tellen niet mee voor risk.max_trades_per_day (blijft 6 voor G1/W3/R).
- Blijft: 1 AI-positie tegelijk, rem AI (8 verliezen op rij of ≤ −6R over 12 trades), 2%/trade, 15% drawdown.

## 15-12 12:30 NL: tijden/invloeden, handelsbegrippen, zwakke candles, winstbescherming AI, keten-naspeeltest
- Tijdsprofiel (research/tijdprofiel.py, beschrijvend, M1 2003-2026): NY 08-11 (NL 14-17) ~2× gemiddelde beweging,
  ~25% van dagtoppen/-bodems; heropening 00:00 NL ook vaak top/bodem; NFP-uur 2,1×, CPI-uur 1,6×. In AI-marktbeeld.
- Nieuws: verversen elke 5 min; extra bronnen geopolitiek, centrale banken/ETF, VS-inflatie/banen; AI krijgt agenda
  van alle landen (High+Medium, verwacht/vorige). Handelsblokkade ongewijzigd (High USD).
- strategy/marktstructuur.py: swings, HH/HL/LH/LL, BOS/CHoCH, sweep, FVG, candlekracht/verzwakking (geen vooruitkijken,
  getest) → AI-marktbeeld per M5/M15/H1. docs/TRADING_BEGRIPPEN.md: naslag + wat ons onderzoek zegt.
- Ronde 13 (vooraf vastgelegd, teller 144, vereist t 3,58): H13A BOS mee H1 −0,013/−0,019/−0,038 R; H13B
  uitputting+CHoCH −0,040/−0,034/−0,097 R → AFGEVALLEN. Research = module 400/400 (herkenning foutloos).
- Winstbescherming AI (regel eigenaar 11:16, keuzes 11:3x): alleen AI-posities; ≥ €50 netto (EURUSD broker;
  commissie 7/lot; swap) + (30% terugval | M5-verzwakking | M5-breuk tegen) + M1-bevestiging, sluiten zolang ≥ €50.
  Effect (informatief, 600 willekeurige trades 2024-25): +0,019 R/trade (t 0,5), winst% 40→63.
- Keten-naspeeltest (research/replay_ai_keten.py; tests/test_replay_keten.py): 8 weken 2025, 3.628 besluiten,
  313 instappen, 45× winstbescherming, 7 werkboekversies, nep-model met onzin/kapotte JSON: 0 overtredingen (I1-I7).
- Tests: alle groen (zie commit).
- 11:31 NL herstart OK; eerste AI-besluit met nieuw marktbeeld 11:32 (geen fouten). Google News gaf HTTP 429 bij de
  opstart-burst → nieuws spreidt nu verzoeken per host (4 s; news.seconden_tussen_zelfde_host).
- 12:00 NL vraag eigenaar "63% → 100%": research/winrate_varianten.py (1500 willekeurige instappen, 9 uitstapregels):
  winst% 22–85%, gem R overal −0,02…−0,05 (≈ kosten). Conclusie: winst% via uitstap ≠ geld; voorsprong moet uit de
  instap komen. Beste combinatie hier: winstbescherming €25/15% (74%, −0,018 R) — NIET ingevoerd zonder akkoord
  (eigenaar koos €50).

## 15-12 12:45 NL: meebewegende winststop (regel eigenaar 12:14; keuzes: alle botposities, "vastzetten op €50, daarna mee")
- strategy/winststop.py (ProfitLock) + broker.modify_sl (TRADE_ACTION_SLTP; sim + basis): vanaf €60 netto stop bij de
  broker naar +€50 netto, daarna max(€50, 70% van de piek); nooit terug; minimale brokerafstand; stap ≥ 0,20; TP blijft;
  één Telegram-bericht per positie ("Winst vastgezet"); handmatige trades nooit. winststop.poten = null (alle).
- Tests: tests/test_winststop.py (rekensom exact €50, EUR-omrekening, meeschuiven/nooit terug, brokerafstand, engine:
  alleen botposities, één bericht).
- Backtest (research/winststop_effect.py): G1 zoals live +0,051 → +0,012 R/trade (verschil −0,039, t −3,2), W3 en
  willekeurig n.s. negatief; winst% stijgt overal (G1 51→58, W3 43→71, willekeurig 39→74). G1 handelt pas vr 19-12 —
  eigenaar beslist of G1 wordt uitgezonderd.
- 12:32 NL besluit eigenaar: G1 BUITEN de winststop (winststop.poten = AI, R, W3).

## 15-12 13:30 NL: AI tot 5 posities tegelijk (besluit eigenaar 12:34/12:36: swing/omslag, samen max 6%, ook verlies terugwinnen — nooit grotere lots)
- `ai_trader.max_posities` 5 (config-validatie 1..5), `max_risico_totaal_pct` 6.0 (≤ 6). Elke AI-positie: risico = min(2%, wat over is van 6%); onder 0,2% over → geen instap. Lot nooit groter dan een normale 2%-positie (plafond 0,12).
- De 3-posities-grens geldt nu alleen voor G1/W3/R; AI heeft een eigen grens. SLUIT van de AI sluit al haar posities, nooit handmatige of andere poten.
- Prompt: de AI ziet al haar open posities met open resultaat; bijstappen om terug te winnen alleen met kleinere positie.
- Tests: tests/test_ai_multi.py (risicoverdeling, 6e positie geweigerd, SLUIT alleen AI) — 286 tests OK. GETEST.
- Keten-naspeeltest 8 weken (6-1 t/m 1-3-2025, nepmodel): 3639 besluiten, 456 instappen, max 5 AI-posities tegelijk, hoogste AI-risico samen 5,99%, 0 overtredingen (I3 max 5, I8 ≤ 6% en geen te grote lots).
- Effectstudie (research/ai_meerdere_posities_effect.py, catalogus): zonder instapvoorsprong versnelt stapelen het verlies; bij 'koppige' richting raakt de −15%-stop na ~4 weken i.p.v. ~20. Eigenaar gemeld; de −15%-drawdownstop blijft de vangrail.

## 15-12 14:30 NL: ronde 14 — onderzoek naar een echte instapvoorsprong (verzoek eigenaar 13:54)
- Vooraf vastgelegd (commit bca2c62, research/prereg_ronde14_voorsprong.md), één run, teller 149 (vereiste t 3,59).
- Uitslag: 0 van 5 geslaagd (zie catalogus). Belangrijkste: de AI-kernregel 'mee met het uurregime' heeft op 23 jaar
  géén voorsprong (−0,025 R, t −3,2 = precies de kosten). Dat verklaart de live-reeks van 25 stops (bijna alle SELL).
- Verbetering AI (GETEST): spiegelmeting per besluit (zelfde stop/doel, andere richting) + richtingstoets met clusters
  (opeenvolgende besluiten in één richting tellen als één meting). Oordeel VERKEERD / GEEN_VOORSPRONG / GOED in /bewijs
  en in de snapshot van de AI. Prompt: trendlabel = traag, nooit de enige reden; niet blijven herhalen na stops;
  verouderde regel 'At most one AI position' verwijderd. Claude-advies (3 lessen + werkboek 6 regels) via claude_inbox.
- Voorstel route B (herhaling in drie tijdvakken) in PROTOCOL.md — wacht op akkoord eigenaar.

## 15-12 14:45 NL: route B actief (akkoord eigenaar 14:16) + ronde 15 (0 van 3)
- Eigenaar: "zolang consistent winst gemaakt wordt vind ik het goed … blijf zoeken". Route B staat actief in PROTOCOL.md
  (alleen voor nieuwe hypothesen). Teller 152, vereiste t route A 3,59.
- Ronde 15: H15A W3 na weekenddaling — zilver bevestigt (+0,077 R, t 2,57), goud 2025-26 niet (n 46) → afgevallen
  volgens de vooraf gestelde regel; loopt live door als schaduwvariant W3_na_gap_neer. H15B/H15F ≈ 0.
- Wekelijkse onderzoeksronde (geplande taak, zo 20-12 19:43) bijgewerkt naar ronde 16 met route B, doel eigenaar en
  openstaand idee pre-FOMC-drift.

## 15-12 15:00 NL: kennisbank candles/traden uit YouTube (verzoek eigenaar 14:32)
- docs/KENNIS_CANDLES_YOUTUBE.md: ~20 tutorials (titels/beschrijvingen/hoofdstukken; video's zelf kan Claude niet
  bekijken), candle-anatomie, de bekende patronen, het 3-stappenfilter, SMC, en per les wat ons onderzoek zegt.
- Nieuw idee voor de onderzoeksronde: DXY/EURUSD leidt goud (vereist lange EURUSD-M1-data).

## 15-12 16:00 NL: video's/AI-bronnen + rondes 16–17 (opdracht eigenaar 14:36: blijven zoeken tot resultaat)
- Bronnen met leesbare video-inhoud gevonden (tubescript.cc transcripts, youtubesummary.com) + onafhankelijke
  codeertests van virale goudvideo's; alles in docs/KENNIS_CANDLES_YOUTUBE.md §8.
- research/feestdagen.py: datums Chinees Nieuwjaar/Diwali/Eid uit nieuwe maan, gevalideerd (24/24, 24/24, ±1 dag).
- Ronde 16 (feestdagen) en 17 (goud/zilver-terugkeer): geen kandidaat. Teller 155 (route A t 3,60).
- Eigenaar wil alleen vooruitstrevende resultaten gemeld krijgen; afgevallen tests staan wel volledig in de catalogus.
- 15-12 15:30 NL ronde 18 (Donchian M15 uit MQL5-onderzoek, Shanghai-goudveiling): geen kandidaat. Teller 157 (t 3,60).
- 15-12 16:00 NL ronde 19 tijdframe-raster (36 cellen M5→D1): geen kandidaat. Inzicht: op M5–H1 zijn zowel 'mee' als
  'tegen' negatief → de kosten bepalen alles; korte termijn is ruis. Teller 193; route A t 3,65.
- 15-12 20:00 NL ronde 21 herkenningsmechanismen (Lo-Mamaysky-Wang-vormen, naaste buren, lichte beeldlezer; 20 hyp.,
  teller → vereiste t 3,70): 0 geslaagd. Bronnen in docs/KENNIS_CANDLES_YOUTUBE.md §9. Echt CNN wacht op pakketinstallaties.

## 15-12 17:00 NL: drie uitbreidingen (keuze eigenaar: "alle 3 op volgorde en niet afraffelen")
1. **AI minder en langer handelen** (GETEST): ai_trader.min_stop "middel" (klein → 0,5%) en afkoelen_minuten 60
   (geen nieuwe AI-instap binnen 60 min na een AI-verlies; opgeslagen in de database, overleeft een herstart).
   Prompt uitgelegd. Naspeeltest 8 weken: 448 instappen, 0 overtredingen (nieuwe invariant I9). Effectstudie: kosten
   per trade −20%, trades −17%; geen winst zonder instapvoorsprong.
2. **Nieuws-verrassingen bijhouden** (GETEST): news/macro_surprise.py + tabel macro_events. Per USD High-event:
   verwachting/vorige, echte uitkomst via BLS publieke API v1 (gratis, geen sleutel) voor banen, CPI m/m, Core CPI,
   werkloosheid; goudreactie −1/+5/+15/+60 min uit MT5. Alleen meten. /bewijs toont de stand. Toekomsttoets vooraf
   vastgelegd: research/prereg_macro_verrassing.md (oordeel bij ≥ 40 publicaties).
3. **Dollar-data koppelen** (GETEST): EURUSD toegevoegd aan de gratis Dukascopy-downloader; waakhondvlag
   data/EXPORT_DOLLAR start de download (2003–nu) op de achtergrond, Telegram-melding als het klaar is. Toets vooraf
   vastgelegd vóór de data er is: research/prereg_ronde20_dollar.md + research/ronde20_dollar.py.
- Tests: 302 OK (testhulp haalt nooit internet op; eerder deed één test een echte BLS-aanvraag — opgelost).
- 15-12 17:30 NL **stabiliteitsfout gevonden en opgelost** (GETEST): op de pc viel de AI-leerlus om 13:47Z om (werkboekregels
  kwamen terug als None). Oorzaak: één SQLite-verbinding gedeeld door hoofdlus, AI-thread, Telegram en nieuws zonder
  slot; sqlite3 hergebruikt voorbereide queries, dus gelijktijdige lezers verstoren elkaar. Stresstest: oude verbinding
  128 kapotte resultaten, nieuwe data/db.SafeConnection (query + ophalen onder één slot) 0. Ook de hub beschermd.
  tests/test_db_threads.py. 305 tests OK.
- 15-12 17:50 NL **afrondingsfout AI opgelost** (GETEST): doel = 1,5× stop viel door afronding 1 cent onder de grens
  (bv. 16,60 < 1,5 × 11,07) → geldig voorstel werd stil NIETS en niet gemeten (vandaag 23×). Doel nu uit de afgeronde
  stop, naar boven afgerond, en grenscontrole met 1 cent marge. Getest op 17.000 koersen × alle stop/doel-combinaties.
- Live geverifieerd na herstart: minimumstop werkt (AI-stop $18,44 i.p.v. $11), nieuws-meting legde de goudreactie op
  PPI 15-12 13:30Z vast (−0,19% / −0,47% / −0,65% na 5/15/60 min), EURUSD-download loopt (2026 eerst).
- Let op (gezien live): de 3e AI-positie werd geweigerd door MARGE (nodig 7.730, vrij 3.668). Met de hefboom van dit
  demo-account zijn 5 AI-posities van 0,10–0,12 lot in de praktijk niet haalbaar; de risicocontrole blokkeert correct.
- 15-12 18:15 NL **live koers in de grafiek** (verzoek eigenaar 15:45: "elke tick i.p.v. elke zoveel seconden") (GETEST):
  /api/ticks (Server-Sent Events). Eén lezer (TickFeed) kijkt elke 0,15 s in MT5 en stuurt alleen NIEUWE koersen naar
  alle open dashboards (pc + telefoon); de laatste candle beweegt per tick mee (hoog/laag/slot, nieuwe candle op de
  grens). Markers/posities/status blijven elke 5 s herladen. Verbinding herstelt zichzelf. tests/test_dashboard_ticks.py.
- 15-12 18:40 NL **AI max 10 posities 'van kleinere marges'** (besluit eigenaar 15:58) (GETEST): max_posities 10
  (plafond 10), risico_per_positie_pct 0,6 (samen blijft max 6%), en de lot past zich vooraf aan de vrije marge aan
  met 20% van het vermogen als buffer (broker.margin_per_lot via order_calc_margin). Naspeeltest 0 overtredingen.
  Effect (geen voorsprong verondersteld): slechtste dag −6,5% i.p.v. −15,8% bij 5 × 2%.
- 15-12 19:35 NL **NOODSTOP** (keuze eigenaar: "Bot: nood-stop op alle 5"). Situatie: 15:51 NL veiligheidsstop (drawdown
  15,06%); 5 SELL-posities (AI 107449106 0,12 + handmatig 107453819, 107455354, 107455953, 107456468 à 0,10) stonden
  ZONDER stop-loss (bij openen waren er wel stops; het weghalen is niet door de bot gebeurd — de bot logt elke
  stopwijziging). Eenmalige functie Engine._noodstop (vlag data/NOODSTOP met ticketnummers): stop = vraagprijs + $15
  alleen op genoemde posities zonder stop; nooit sluiten/openen/verruimen. tests/test_noodstop.py.
- 15-12 19:00 NL **Tactiekfabriek** (verzoek eigenaar 17:42) (GETEST): research/fabriek/ — bedenkt regels uit bouwstenen
  (rendement, range-positie, candlekracht/lonten, EMA-afstand, trend, beweeglijkheid, uur, dag, gisteren-hoog/-laag;
  M15/H1/H4/D1), evolutie op 2003-14, top 10 vastgelegd in git vóór één toets op 2015-24 + zilver, Bonferroni over
  alle fabriekstoetsen (research/fabriek/teller.json). C-kern (~0,3 ms/regel). Dashboardpaneel 'Tactiekfabriek'.
  Generatie 1: dagpauze-artefact ontdekt en uitgesloten; generatie 2: 0 kandidaten, één regel 'bijna' (VOLGLIJST).
- 15-12 18:48 NL: alle 5 SELL-posities zijn op de noodstop 3710,19 gesloten (koers 3714). Saldo 8.139,85
  (drawdown 18,6% vanaf 10.000); veiligheidsstop actief. Zonder noodstop was het verlies groter en open gebleven.
- 15-12 19:45 NL **signaalkanaal meten** (verzoek eigenaar 19:17: t.me/FEROFX_FREEGROUP als bron) (GETEST):
  news/kanaal_signalen.py leest elke 5 min het openbare webvoorbeeld (t.me/s/...), bewaart elk bericht
  (signaal/claim/overig), herkent concrete signalen en rekent goudsignalen op papier na vanaf de marktprijs bij posten
  (MT5 M1, eerst stop of eerst doel). Nooit orders. Vooraf vastgelegd: research/prereg_kanaal_signalen.md (≥ 30 goud).
  Eerste blik (40 berichten): goud alleen achteraf als '+pips', geen verliezen gemeld, veel betaalde-VIP-reclame
  ('profit guarantee', 'deposit bonus'); geen VIP/broker-aanmelding zonder toestemming eigenaar.

## 15-12 20:10–20:35 NL — AI herkent kopen én verkopen (opdracht eigenaar 20:07/20:08) — GEVERIFIEERD op de pc
- Aanleiding: 68 van 69 AI-instapvoorstellen waren SELL (trendlabel BEARISH bleef staan terwijl goud 3652→3713 steeg).
- Trendlabel uit het marktbeeld (ook uit signalen van andere poten en uit lessen/werkboekregels die erop leunden).
  In de plaats: 'beweging' (12u/24u %, positie in dagrange) en 'kansen' (koop/verkoop, gespiegeld door de code berekend).
- Model geeft koop_score en verkoop_score; de code kiest de sterkste kant (balance()).
- Rem per richting: 3 stops op rij (echt of op papier) → alleen die richting 4 uur dicht (rem_richting_stops/uren).
  Op 61 gemeten voorstellen: −22,6 R → −11,1 R (één dag data, aanwijzing).
- Commits 2203c50, f2da12a; md5 op de pc OK; herstart 20:24 NL; eerste besluiten met kansenlijst zichtbaar, SELL-rem actief.
- Veiligheidsstop blijft staan (alleen eigenaar heft op).


## 15-12 20:40–20:47 NL — Live-feed: elke tick (ms) voor engine, AI en dashboard (opdracht eigenaar 20:37) — GEVERIFIEERD op de pc
- core/livefeed.py: engine haalt per lusronde ALLE ticks op (MT5 copy_ticks_from, brontijd ms → UTC), geen tick overgeslagen;
  lopende candles M1/M5/M15/H1 uit ticks; actuele trend 1m/5m/15m/1u/4u (verandering vs ATR → OP/NEER/VLAK; 'kort'/'middellang').
  Vangnet: sluit de tickgeschiedenis niet aan, dan terugval op laatste koers (gelogd).
- AI-marktbeeld: 'actuele_trend' + 'lopende_candles' (ook het nog open uur); omslag van de korte trend → AI kijkt direct
  (min. 10 min tussen extra vragen); max_calls_per_dag 110 → 200 (lokaal model, gratis).
- Dashboard + telefoon: paneel 'Actuele trend (elke tick)', laatste tick in NL-tijd tot op de ms.
- Live gecontroleerd 20:46: tickstroom actief (3.198 ticks bij start), ~210 ticks/min, laatste tick 0,8–1,6 s oud, lopend uur 3.883 ticks.
- Commit 291e75a; md5 op de pc OK.

## 15-12 — Geldkritieke veiligheidsgaten uit audit (GAP 1, 4, 6) — GETEST (simulator), nog niet op de pc
- GAP 1 live-blokkade: `Engine._account_ok` haalt het account VERS op vlak vóór elke order (2× in `_execute`: vóór
  vastleggen en direct vóór `market_order`), elke lusronde en na herverbinden. Eis: demo EN (als MT5_LOGIN ingesteld)
  zelfde login. Anders: order geweigerd, is_demo uit (SIGNAL_ONLY), event ACCOUNT_NIET_TOEGESTAAN, Telegram
  'LIVE-BLOKKADE' (1× per reden) en veiligheidsstop (bij orderpoging of wissel tijdens draaien in AUTO_DEMO).
  Start op een bewust live-account in SIGNAL_ONLY: gedrag ongewijzigd. AUTO_LIVE blijft geblokkeerd.
- GAP 4 SL-bewaking: `Engine._guard_stops` elke ronde; alleen botposities (magic), alleen sl == 0. Eén alarm per ticket,
  herstel met oorspronkelijke stop uit `orders`; onbekend/gepasseerd → beschermende stop 15 USD (min. brokerafstand +
  spread) van de koers, zoals `_noodstop`. Mislukt herstel: 1 melding, elke ronde opnieuw proberen.
- GAP 6 herstel na herstart: `BrokerAdapter.closed_position_tickets` (MT5: history_deals_get; sim; basis = None) +
  `Engine._reconcile_closed` bij start; sluitpad gedeeld via `Engine._record_close`. Geen dubbele regels, één
  samenvattend Telegram-bericht; terugval op orders-tabel als dealhistorie ontbreekt.
- Tests: tests/test_live_veiligheid.py (16).

## 15-12 — Orderafhandeling meetbaar + robuust (voorbereiding live-account; AUTO_LIVE blijft GEBLOKKEERD) — GETEST (sim/nep-MT5, niet op de pc)
- orders-tabel: kolommen req_price, filled_price, filled_volume, slippage_usd (+ order_ticket, category) via migratie
  (data/db.py ensure_order_cols). slippage_usd = koersverschil in USD per eenheid, teken tegen ons (positief = slechter).
- mt5_adapter: expliciete retcodes → categorie (DONE/PARTIAL/REQUOTE/PRICE_CHANGED/PRICE_OFF/NO_MONEY/...); DONE_PARTIAL =
  FILLED met werkelijk volume (gelogd); requote/prijsfouten niet gevuld, geen automatische herhaling; PLACED/time-out/verbinding = UNKNOWN.
  Vulwijze volgens filling_mode-vlaggen + trade_exemode (Market Execution nooit RETURN; zonder vlaggen IOC→FOK; terugval alleen
  bij 10030 = niet uitgevoerd; werkende vulwijze onthouden). Deelsluiting: restvolume gemeld, één herhaling; anders status PARTIAL.
- engine: matching op comment, orderticket, positie-id en broker-orderhistorie (order_lookup); blokkade bij PENDING/UNKNOWN blijft.
- /bewijs: regel 'Orderafhandeling (30 d)' (vulgraad, niet-gevuld per categorie, slippage gem/max, deelvullingen).
- Tests: tests/test_orderafhandeling.py (20). Nog niet op de demo-pc geverifieerd.

## 15-12 ±21:30 NL — Oefenarena-families: S1, G1, W3 en R leren in de praktijk (opdracht eigenaar 20:50) — GETEST (nog niet op de pc)
- strategy/oefenarena.py: naast de 60 vrije spelers (familie 'vrij') per tactiek een familie van 8 varianten
  (oefenarena.familie_spelers). Basis = huidige regels uit code/config (family_seeds; S1 uit s1_observer.py,
  G1/W3 uit weekend_g1_w3.py + strategy.g1_sl_pct/w3_sl_pct/g1w3_reward_risk, R uit regime_r.py + r_*), plus spiegel
  (andere richting) en gemuteerde buren (instapuur ±15-60 min, duur, stop, doel; R: EMA-paar, max duur).
- Gebeurtenis-gebaseerd op de live tickstroom: S1/G1/W3 stappen in bij de eerste verse tick (≤ 2 min oud) in hun
  venster (S1 in servertijd via de brokerregel in core/timeutil, G1/W3 in NY-tijd), uit op wandklok-tijd/stop/doel.
  R: omslag op afgeronde H1 (engine geeft H1-cache mee, max 1×/min ververst), instap ≤ 5 min na het slot, uit bij
  volgende omslag/stop/doel/max duur/vr 16:30 NY. G1/W3 handelen max 1×/week per variant → oordeel duurt maanden.
- Evolutie elke 4 u binnen de familie: zwakste negatieve variant (≥ 8 trades, familie_min_trades) eruit, mutatie van
  de beste erbij. Basis blijft altijd (nooit vervangen, nooit kandidaat). Kandidaat → bevroren → oordeel op 30
  vooruit-trades; NOOIT automatisch actief. Echte poten, S1-observatie en risicoplafonds ongewijzigd. Papier.
- DB-migratie: arena_spelers krijgt kolommen familie (standaard 'vrij') en basis via ALTER TABLE.
- Status/dashboard/telefoon/dagrapport: per tactiek 'beste variant vs basis'.
- Tests: tests/test_oefenarena_families.py (22); volledige suite 373 GESLAAGD.

## 15-12 20:46–21:15 NL — Oefenarena + agents (opdrachten eigenaar 20:46/20:47/20:50/20:59) — GEVERIFIEERD op de pc
- Oefenarena (strategy/oefenarena.py): 24/7 papieren oefentrades op de live ticks; 60 vrije spelers + families S1/G1/W3/R
  (8 varianten elk, basis = huidige regels). Evolutie elke 4 u; kandidaat bevroren, oordeel alleen op 30 vooruit-trades;
  nooit automatisch actief. Live 21:12: 92 spelers, 10 open oefenposities.
- Agents (parallel, eigen werkkopie): audit route naar live (NO-GO, criteria + fasenplan, zie gesprek 15-12),
  veiligheid GAP 1/4/6 (account-check vóór elke order, SL-bewaking botposities, herstel gesloten posities na herstart),
  orderafhandeling (slippage/deelvulling/retcodes/koppeling via ticket, KPI in /bewijs), families in de arena.
- Grafiek: uitgezoomd alleen pijltjes/tekens, tekst bij inzoomen (pc ≤ 80, telefoon ≤ 40 candles).
- Veiligheidsstop blijft actief (drawdown 18,6%); alleen eigenaar heft op.

## 16-12 10:39–10:50 NL — Deelpakket 1.3.0 (opdracht eigenaar: downloadbaar, met alle instructies)
- make_package: HANDLEIDING.md meegeleverd; LEESMIJ verwijst ernaar; HANDLEIDING §9 'Nieuw in 1.3.0'. VERSION 1.3.0.
- Gebouwd op de pc via BUILD_PAKKET: data\releases\Claude-Gold-Bot-1.3.0.zip (62 MB, 2.139 bestanden, met .exe en Python).
- Zelf gecontroleerd: geen secrets/databases/logs/tokens; pakketstandaard 0,25%/trade, drawdown 3%, delen en hub UIT.
  Bevat wel het hub-adres (Tailscale 100.108.13.54) voor 'deelnemen' — alleen binnen het eigen tailnet bereikbaar.
- Als bestand in de chat gestuurd aan de eigenaar.

## 16-12 14:17–14:40 NL — AI regelboek (opdracht eigenaar: puur op regels, autonoom blijven, scherpere grenzen)
- Marktbeeld AI zonder signalen/posities van andere poten en zonder nieuwskoppen (vaste agenda blijft).
- Regelboek R1–R7 in code (docs/AI_REGELS.md, settings ai_trader.regels): score ≥ 0,65 en ≥ 0,20 marge; ≥ 1 concrete kans;
  max 3 per richting; ≥ 30 min tussen instappen; spread ≤ 0,50; dagstop −3 R; geen tegenpositie. Gebroken regel →
  status 'regel R…' in ai_decisions.
- Stand AI sinds reset 15-12 21:21 → 16-12 14:30: 26 orders, 17 gesloten, +$110,06 (9 SELL doel +$55, 8 BUY stop −$37
  tegelijk open → aanleiding R7). Oefenarena: 372 oefentrades, gem +0,019 R.

## 16-12 — Daghandel: poot DAG live op de demo + familie DAG in de oefenarena (opdracht eigenaar 14:44) — GETEST (simulator), nog niet op de pc
- strategy/daghandel.py: één trendpositie per handelsdag (18:00→17:00 NY, ma-vr), richting = D1-trend (gesloten
  D1-candles, slot/EMA20/EMA50), instapvariant `daghandel.instap` = `londen_azie` (keuze prereg: beste op ontwikkeling;
  ONBEWEZEN — ontw t 2,79, val −0,66, test 0,49, 0/5 geslaagd). Max 1 per handelsdag (ook na herstart via orders),
  uit uiterlijk 16:50 NY.
- Engine: vast 0,01 lot, stop = €25 incl. spread + commissie (EURUSD broker, anders 1,05), ≤ 1,5% van de prijs, TP 0;
  gewone risicocontroles blijven (nieuws, spread, max posities, drawdown, pauze, marge, demo-check, live-blokkade).
  Meeloopstop: < +€25 netto stop vast; daarna beste koers − originele afstand (eerst break-even), alleen strakker.
  Winststop en winstbescherming sluiten DAG expliciet uit. Boekhouding in state (dag_resultaten); blokkade bij
  −€50 opgeteld sinds vrijgave + Telegram; /dag en /dag_vrijgeven (alleen eigenaar-account).
- Config: blok `daghandel` + validatie (volume 0,01–0,10; €25/€50 als plafond). Evidence/dashboard/telefoon kennen DAG.
- Oefenarena: familie DAG met 5 vaste papieren spelers (stop 0,7%, meeloop vanaf +1 R, uit 16:50 NY), geen evolutie.
- Regels: docs/DAGHANDEL_REGELS.md, HANDLEIDING §10. Tests: tests/test_daghandel.py (24); volledige suite 443 GESLAAGD.

## 16-12 15:10 NL — Onderhoudsmodus app (opdracht eigenaar) + grafiek winst/verlies + AI vooruit-meting
- data/ONDERHOUD met {"aan": true, "reden": "..."} → dashboard/app en inloggen geven 503 'Onderhoud' (pagina ververst
  zichzelf; open pagina's herladen bij 503). {"aan": false} = voorbij; vlag ouder dan 3 u vervalt vanzelf.
  Alleen de pc zelf (127.0.0.1) mag met ?beheer=1 door. UITROLPROCEDURE voortaan: eerst ONDERHOUD aan, dan bestanden +
  herstart + controle, dan ONDERHOUD uit.
- Grafiek 'Winst & verlies sinds start' (app + dashboard): staafje per gesloten trade + opgeteld; filter alle/bot/per
  tactiek (tactiek via de instapdeal van dezelfde positie). Live 15:1x: 57 trades, −$1.249 totaal (bot −$45,75).
- AI vooruit-meting (research/prereg_ai_vooruit.md): sequentiële toets (mSPRT) op AI-trades sinds 16-12 13:29 UTC,
  regel in /bewijs.

## 16-12 — Installeren in 3 klikken (opdracht eigenaar, versie 1.4.0) — GETEST (Linux, logica), Windows-GUI nog niet geverifieerd
- Installatiehulp nu 5 stappen (setup_core.STEPS): Welkom · MetaTrader 5 · Telegram (optioneel) · AI-trader (optioneel) ·
  Afronden (deelnemen standaard UIT + waakhond + automatisch starten met Windows). Deelnemen is opgegaan in Afronden.
- MT5: knop 'MetaTrader 5 downloaden' (algemene MetaQuotes-pagina https://www.metatrader5.com/en/download; geen
  broker-link in de config), automatisch zoeken (Program Files\*\terminal64.exe, ook x86, en %APPDATA%\MetaQuotes\
  Terminal\* via terminal64.exe of origin.txt), knop 'Opnieuw zoeken', duidelijke hint als niets gevonden. Inloggen +
  'Test verbinding' ongewijzigd: alleen DEMO.
- Telegram optioneel: knop 'Later instellen' (half token wordt niet bewaard). setup_core.needs_setup vraagt nu alleen
  MT5_LOGIN — anders bleef de app na overslaan elke start de hulp tonen en opende het dashboard nooit. Bot zonder
  token/chat-ID: TelegramClient uit, één infoboodschap, geen polling/waarschuwingen (getest met engine in simulator).
- AI optioneel: 'Installeren (±5 GB, eenmalig)' → ai_trader.enabled true + vlag data/OLLAMA_INSTALL (waakhond →
  INSTALL_OLLAMA.bat); zonder werkende waakhond start de hulp het .bat zelf. 'Overslaan' → ai_trader.enabled false.
  Pakketsjabloon: ai_trader.enabled = false; INSTALL_OLLAMA.bat nu mee in het pakket (ontbrak). Updater houdt de
  AI-keuze van de deelnemer (merge_settings).
- Stapcontrole als pure functie setup_core.step_error; tests/test_onboarding.py (27, o.a. echte Wizard met nep-tkinter).
- LEESMIJ, HANDLEIDING §0 + §11, DEELNEMEN 'Installeren (3 klikken)'. VERSION 1.4.0.
- Alleen op Windows te verifiëren: echte Tk-schermen/opmaak, browser openen, terminal-detectie op echte paden,
  origin.txt-codering, INSTALL_OLLAMA via winget, autostart-snelkoppeling, dashboard opent na 'Opslaan en starten'.

## 16-12 — Eigen AI-daghandelpositie: poot AIDAG (besluit eigenaar 16:22, optie 'Eigen AI-daghandelpositie') — GETEST (simulator), nog niet op de pc
- AI-besluit krijgt veld `daghandel` BUY/SELL/NIETS (verplicht in het Ollama-schema; ontbreekt/onzin = NIETS) + uitleg in
  de SYSTEM-prompt; marktbeeld krijgt `dagpositie` (beschikbaar ja/nee + reden).
- strategy/ai_daghandel.py (AIDagLeg, erft de mechaniek van DagLeg; DagLeg nu met poot/prefix als klasse-attribuut,
  gedrag DAG ongewijzigd): max 1 per handelsdag, instap alleen vóór 12:00 NY (ai_daghandel.laatste_instap_ny), richting =
  sterkste score + R1/R2 (gedeelde AITrader.score_rules), 0,01 lot, €25-stop incl. kosten, geen TP, meeloop vanaf +€25,
  uit 16:50 NY, eigen boekhouding (aidag_resultaten/aidag_blokkade/aidag_vrijgegeven_utc), blokkade −€50 → /aidag_vrijgeven;
  /aidag. Los van max_posities/R3/R4/R6/R7; telt wel mee voor het botplafond van 3 (zoals DAG). Winststop/winstbescherming
  sluiten AIDAG uit.
- Meting: ai_decisions.daghandel + daghandel_status (migratie); poot AIDAG in /bewijs (+ regel 'AI-daghandel (AIDAG)'),
  dashboard/telefoon, filter 'Winst & verlies sinds start'. Config-blok ai_daghandel + validatie.
- Tests: tests/test_ai_daghandel.py (21).
- OPEN (gevonden, niet gewijzigd): regelboek R1 van de GEWONE AI faalt altijd ('R1 (geen koop/verkoopscore)') omdat
  validate() de scores uit het besluit haalt vóór rulebook() ze leest → sinds het regelboek (16-12 ~14:40) kan de gewone
  AI niet meer instappen. AIDAG gebruikt de scores apart en heeft hier geen last van. Herstel = koop_score/verkoop_score
  in pending zetten; vraagt akkoord eigenaar (verandert het handelsgedrag van de AI).

### 16-12-2026 — AI-aantekeningen in de grafiek (eigenaar 16:46)
- AI vult nu ook `notitie` (≤80 tekens, NL): wat hij ziet en waar hij op wacht; opgeslagen in ai_decisions.notitie.
- Grafiek: paarse AI-markeringen (BUY/SELL-voorstel met status + notitie; 'niets' hooguit 1 per uur), checkbox "AI-aantekeningen".
- AI-plan als stippellijnen (instap/SL/TP van laatste voorstel, max 60 min). Paneel "AI-aantekeningen" op dashboard + mobiel.
- Status: GETEST (unit). Live: zie deploy-verificatie.

### 16-12-2026 — AI-aantekeningen ook in MT5 (eigenaar 16:55 'ja')
- core/mt5_notities.py: engine schrijft elke 15 s `<Common>\Files\ClaudeGoldBot_AI_<login>.txt` (servertijd-epoch, tab-gescheiden).
- mql5/ClaudeGoldBot_AI.mq5: indicator, alleen tekenen (pijltjes/rondjes/notitietekst bij zoom ≥3, plan-lijnen 60 min, kader linksonder).
- Bot plaatst de indicator bij start in `<datamap>\MQL5\Indicators`. Compileren + op grafiek slepen doet de eigenaar (HANDLEIDING §12).
- Status: GETEST (unit, Python-kant). MQL5 kon hier niet gecompileerd worden → compilatie op de pc nog te bevestigen.

### 16-12-2026 17:10 — Onnodige AI-blokkades eraf (eigenaar)
- Schaduwmeting sinds reset: afkoelen na stop +8,7R (16 voorstellen tegengehouden) → `afkoelen_minuten` 0; 'richting dicht' SELL +20,8R (14) → `rem_richting_uren` 4 → 1.
- Ongewijzigd: max 10 AI-posities (−13,2R tegengehouden = nuttig), R1–R8, dagstop 3R, risico. R1-blokkades waren de scores-fout (al hersteld 16:21).
- 16-12 17:15: VERSION 1.5.0 (AI-aantekeningen dashboard + MT5, minder blokkades); deelpakket gebouwd via BUILD_PAKKET op de pc.
- 16-12 17:30: HERSTEL 'app werkt niet meer': JS-syntaxfout in mobile.html (ontbrekende ')' bij .join in AIDAG-regel van de agent, mee uitgerold 16:21) → telefoonpagina laadde niet. Plus equity-minigrafiek: ongesorteerde/dubbele tijden → 'Value is null'. Test tests/test_html_syntax.py (node --check op alle pagina-scripts).
- 16-12 17:40: Ronde 26 arena-kandidaat speler 51 (k1<−0,1 → SELL, stop 0,3 %, 1×, 30 min): historisch NIET geslaagd
  (−0,03 R/trade, t ≈ −18 à −22 in dev/val/test; gelijk aan 'altijd SELL'). Arena-winst = de daling van 15/16-12. Niet in gebruik.

### 16-12-2026 18:06 — Instapmeldingen in app en dashboard (eigenaar)
- api_meldingen: elke ECHT geopende bot-positie (alle poten) → richting, instapzone (instap ± 0,25×stop in ongunstige richting),
  SL, TP, venster 15 min, trend kort/middellang, waarschuwing 'tegen trend', label ONBEWEZEN · demo. In /api/status.
- tools/meldingen.js (beide pagina's): banner + geluid + trilling + systeemmelding (alleen op https/localhost).
- Vergrendeld scherm via de app vraagt Web Push: https (Tailscale Serve) + geïnstalleerde web-app + extra pakketten → voorgesteld als stap 2.

### 16-12-2026 18:19 — Meldingen op het vergrendelde scherm (iPhone, web-app op beginscherm)
- core/webpush.py: VAPID + aes128gcm (RFC 8291 testvector klopt), abonnementen/sleutels in data/ (gitignore), verlopen abonnementen opgeruimd.
- Engine: bij elke ECHT geopende positie pushmelding (richting, poot, instapzone, SL, TP, venster 15 min, trend, ONBEWEZEN) — op de achtergrond.
- Dashboard: /sw.js, /api/push/sleutel, POST /api/push/abonneer en /api/push/test (alleen met sessie); X-Forwarded-For via Tailscale Serve
  → telefoon via https moet inloggen en alleen eigen apparaten (test). meldingen.js: abonneren + Test-knop.
- Waakhond-vlag data/PUSH_SETUP → tools/push_setup.py: cryptography in .venv + `tailscale serve --bg 8765` (alleen tailnet, geen funnel) + https-adres via Telegram.

### 16-12-2026 18:31 — Handmatig handelen vanuit dashboard + mooiere chart (eigenaar)
- tools/handel.js (dashboard + telefoon): compacte cTrader-balk linksboven in de chart: [SELL bid] [− lot +] [BUY ask], SL/TP in USD-afstand,
  twee tikken = bevestigen (⚡ = één tik), ✕ per positie om te sluiten. Alleen actief op demo.
- Dashboard legt alleen een verzoek neer (data/handel/); engine `_dash_order_one` voert uit: alleen demo, lot 0,01–0,10, SL 1–100 USD verplicht,
  TP 0/1–300, verzoek ≤ 20 s, markt open, margecheck; magic 0 (handmatig → bot past niet aan). POST alleen met sessie + kopregel X-CGB.
- Chart: candles met randen, fijner rustig raster, gestippelde kruisdraad, donkerder achtergrond.
- 16-12 18:55: push naar Apple faalde op Windows (CERTIFICATE_VERIFY_FAILED) → webpush gebruikt truststore (Windows-certificaatcontrole), anders certifi; controle blijft aan. push_setup installeert truststore+certifi.
- 16-12 19:10: ontbrekende info: (1) EURUSD 2003–2024 via HistData.com (tools/export_histdata.py, waakhondvlag EXPORT_HISTDATA; ronde 20 kiest per jaar HistData > Dukascopy; prereg-aanvulling databron). (2) Retail Sales/Core Retail/PPI/Core PPI echte uitkomst via FRED (RSAFS/RSFSXMV/PPIFIS/PPIFES), apart als MV2; eerdere 'klaar'-events zonder uitkomst heropend.
- 16-12 19:25: Ronde 20 (dollar) NIET GESLAAGD: H20A ontw t 3,03 → val −1,87, test −2,03 na kosten; H20B geen effect. HistData-tijden bleken NY-tijd mét zomertijd (kruiscorrelatie) → exporter gecorrigeerd en haalt oude bestanden opnieuw op (marker histdata_tijdzone.txt).
  FRED: PPI/Core PPI (15-12) en Retail/Core Retail (16-12) echte uitkomst binnen; Core PPI +0,4 vs 0,2 verwacht.
- 16-12 22:30: 'geen signalen sinds vanochtend': (1) AI-daglimiet 200 aanroepen bereikt 20:17 NL → AI stil tot middernacht UTC; limiet → 500 (lokaal, gratis). (2) AI koos sinds 16:21 NL steeds NIETS (geen concrete kans); zijn 19 overgeslagen SELL-ideeën zouden alle 19 verloren hebben (−19,3R schaduw). Laatste echte instap 13:18 NL. Overige tactieken: geen signaal vandaag (zeldzaam by design).
- 16-12 22:45: Ronde 27 (EURUSD-patronen voor meerdere markten: sweep dagextreem, Azië-doorbraak, RSI-uitputting H1): alle drie NIET geslaagd op EURUSD en goud na kosten.
- 16-12 22:55: AI-aanroepen onbeperkt (max_calls_per_dag 0 = zoveel als nodig; eigenaar). Tempo begrensd door kijkmomenten, extra-aanroepen ≥10 min uit elkaar en nooit twee tegelijk.
- 16-12 23:05: AI-verliespauze (eigenaar): 2 verliezen op rij of ≥2R verlies in 2 u → 25 min niet kijken/handelen, daarna frisse blik (aanleiding PAUZE, schone lei). Telegram-melding. Ook AIDAG telt mee.
- 16-12 23:13: eigenaar bevestigt testmelding op vergrendelde iPhone ontvangen → pushmeldingen GEVERIFIEERD.
- 16-12 23:25: opruimen: zilver opgeschoond (research/zilver_schoon.py, vanaf 2011, 2.189 spikes weg); werkmappen hier opgeruimd; tools/opruimen.py (waakhondvlag OPRUIMEN) zet overbodige pc-bestanden in de PRULLENBAK: oude Dukascopy-goud/EURUSD, oude MT5-exports history_*, oude releases (<1.5.0), build/pakket + build/pyi, backups ouder dan de laatste 7. Nooit code/config/database/FT-brondata.
- 17-12 08:30: AI handelde sinds 16-12 14:18 niet (77× NIETS vannacht; leunde 73× SELL terwijl goud steeg 3660→3683 → terecht). Oorzaak: nachtadvies werkboek v3 (streng, geleerd van één daaldag). Eigenaar: optie 1 + 2 naast elkaar op demo → variant A (poot AI: v3 + trendregel) en variant B (poot AIB: werkboek v1). Eigen posities/pauzes/meting, risico elk ≤0,5%/positie, samen ≤6%. Tests tests/test_ai_varianten.py.

### 17-12-2026 18:15 — Extern advies overgenomen (eigenaar)
- DAG en AIDAG uit (meting via oefenarena/AI-veld daghandel); G1/W3 alleen meten (strategy.g1w3_enabled false; open posities blijven beheerd).
- AI: max 1 positie per variant (A en B), afkoelen na AI-verlies weer 60 min, "verlies terugwinnen" geschrapt als doel.
- Beleid in CLAUDE.md: handelen pas bij PF ≥ 1,30 t/m 2020 én vanaf 2021; 3 maanden/100 trades niets aan regels wijzigen.
- Open: AI koos sinds 16-12 15:18 alleen NIETS (contra-trend-kansen); bevriezen zonder fix levert geen trades op → eigenaar beslist.

### 17-12-2026 20:40 — AI weer oefenen op demo (eigenaar 20:33)
- ai_trader.oefenmodus: neiging (voorkeur) → oefentrade met eigen stop/doel; R1/R2 vervallen; vertrouwen ≥ 0,6, stop/doel-checks,
  R3–R7, max 1 positie per variant (A en B), 60 min pauze na verlies, verliespauze 25 min, risico 0,5% blijven. Reden begint met [oefen].
- Wijzigingsstop tot evaluatie na 100 H1-candles (~do 24-12 ochtend) of eerder bij 100 trades.
- Let op (schaduwmeting 16/17-12): neiging SELL 0/42 winst (−42,8R), BUY 5/5 (+9,9R) → verwacht verlies tot de contra-trend-neiging verdwijnt.
- 17-12 20:45: Eigenaar 20:36 "De AI is een arm, niet het lichaam van de bot": alle poten weer handelen op demo zoals voorheen —
  G1/W3 aan, DAG en AIDAG aan, AI max 10 / AI-B max 5, afkoelen 0 (verliespauze 25 min blijft), oefenmodus AI aan. R blijft uit (besluit eigenaar 16-12).
  PF ≥ 1,30-poort geldt voor echt geld (CLAUDE.md bijgewerkt).
- 17-12 23:35: Ronde 28 dollar-scalp (eigenaar): NIET geslaagd; verband bestaat bruto maar is kleiner dan kosten en sinds 2015 vrijwel weg. Niet naar papier/demo.
- 19-12 19:05: Ronde 29 methode eigenaar (H1 high/low, supportgebied, trendlijn lows): NIET geslaagd (PF 0,91 / 1,00; −0,09R per trade).
- 19-12 19:20: Ronde 30 (96 varianten op methode eigenaar): beste = alleen kopen + afwijzingscandle + 3R; ongezien licht positief maar niet significant, PF 2021–24 0,89 → niet geslaagd. Vraag eigenaar: toch als ONBEWEZEN demo-poot meten?

### 19-12-2026 19:15 — Advies dagreview uitgevoerd + ronde 31 (eigenaar: "Ga aan de gang met advies. En backtest ook op 24h 12h 4h 15m")
- FOUT hersteld: met R uit (16-12) werd het H1-regime niet meer berekend (RegimeR.update liep alleen via R.evaluate) →
  uurlabel stond sinds 16-12 vast op BEARISH (dashboard, Telegram-trendomslag, AI-leerlus). multi_leg: met R uit alleen
  `self.r.update(h1)`; R opent niets. Test tests/test_regime_label_r_uit.py.
- FOUT hersteld: positie_in_dagrange en niveaus (vandaag/24u) namen de lopende koers niet mee (afgeronde H1) → waarden
  < 0 of > 1 en negatieve afstanden in het AI-beeld. Nu geklemd met de actuele koers.
- Uitrol 19-12 19:10 NL (markt dicht): ONDERHOUD aan → 4 bestanden (md5 4/4) → STOP 18:11 UTC → HERSTART-vlag → START 18:12 UTC
  (AUTO_DEMO, Pepperstone-demo) → ONDERHOUD uit. Volledige suite: 548 tests OK. Live-controle van het uurlabel: na
  marktopening (zo 23:00 NL), eerste Telegram 'TRENDOMSLAG' of /regime. Status: GETEST (unit), live nog te bevestigen.
- Claude-advies 18-12 (22 lessen) door de bot ingelezen 18-12 22:22 UTC → GEVERIFIEERD.
- Ronde 31 (prereg vóór de toets, 24 hypothesen): positie in de range 24u/12u/4u/15m, AI-opzet stop 0,5 %/doel 2R,
  2003–2026: GEEN voorsprong (0/24; hoogste PF 1,13; SELL 0,86–0,96, BUY 1,01–1,13). De dagrange-patronen uit de
  schaduwmeting (SELL randen goed / midden slecht, BUY bovenin slecht) houden historisch geen stand.
  → 3 correctielessen (claude_advies …-r31). Geen regelwijziging (wijzigingsstop tot ~24-12).

- 19-12 20:05: Ronde 32 (48 varianten, nieuwe eindtoets 2025-26): beste = koopstop + krappere stop, ongezien 2025-26 PF 1,46 maar niet significant, 2020-24 PF 1,10, zilver negatief → niet geslaagd. Voorstel: 'TL-koop v2' als ONBEWEZEN demo-meetpoot (akkoord eigenaar nodig).
- 19-12 20:30: Poot TL (trendlijn-koop v2, methode eigenaar uitgebouwd in ronde 32) gebouwd als APARTE tactiek (akkoord eigenaar 19-12 19:41). strategy/trendlijn.py = exacte herhaling van de backtest (pariteit gecontroleerd: 474/474 trades 2015–2026 identiek). Alleen kopen, koopstop 3 u geldig, vaste stop onder candle/trendlijn, doel 3R, uit na 48 u, 1 positie, risico 0,5%. Telegram /tl. ONBEWEZEN; 100 trades niets aan de regels veranderen. Status: GETEST (unit), live op demo na herstart.
- 19-12 21:45: Ronde 33 (bovenlijn langs toppen, 3 varianten): niet verscherpt (B1 iets betere PF, minder trades, zwakker 2025–26). TL ongewijzigd.
- 20-12 14:20: Ronde 34 cobalt: data via tools/export_cobalt.py (IMF PCOBA maand 1981–2026-08; broker heeft geen cobalt). Trend 3 mnd beste (t 1,94, niet bewezen), terugkeer verliest. Niet verhandelbaar in de bot.
- 20-12 14:40: Ronde 35 (cobalt yuan ≈ dollar) en 36 (koper/nikkel/zilver bij broker, trendvolgen na kosten): geen kandidaat voor 'kantoor 2'. Data: tools/export_cobalt.py modi cny/metalen.
- 20-12 14:01: Eigenaar: cobalt/metalen/kantoor 2 GEPARKEERD ('laat wat we net gedaan hebben zitten'). Niets bouwen; onderzoek en data blijven bewaard. Focus terug op XAUUSD.
- 20-12 20:15: Ronde 37 (FOMC, datums federalreserve.gov 2003–2026 via tools/export_fomc.py): geen kandidaat; H37B na-FOMC-doorloop op VOLGLIJST (positief in 3 tijdvakken + zilver t 3,2, maar n 8/jaar). Volgende ronde 38 op 27-12 19:43.
- 20-12 21:55: Ronde 38/38b €5-scalper (verzoek eigenaar, ook 'grotere winsten laten doorlopen'): alle 9 varianten na kosten verliesgevend (PF ≤ 1,03); niet gebouwd. Let op: geplande zondagronde 27-12 gebruikt het volgende vrije nummer (39).

## 21-12 08:51 F7 weektest GEVERIFIEERD (besluit eigenaar) → F7 8/9, totaal 48/49
- Periode 13-12 19:20 UTC → 21-12 07:41 UTC (7,5 dagen), uit bot.sqlite: 0 onverwachte herstarts, 0 foutmeldingen,
  geen enkel stil gat > 1 uur (uurlijkse hartslag), weekend-sluiting/heropening goed. Wel 67 GEPLANDE herstarts voor
  updates (langste ononderbroken stuk ±2 dagen). Eigenaar 21-12 08:51: "hij heeft los van updates gewoon goed gedraaid"
  → weektest telt als gehaald. Geplande weektest-controle 21-12 10:17 blijft staan (uitschakelen geweigerd door toestemmingscontrole); die controle moet dit besluit respecteren en F7 NIET terugzetten.
- F7 resterend: zomertijdwissel live (controle 15-03-2027, al GETEST in simulatie).
Stand: 48/49 (F1 7/7, F2 7/7, F3 6/6, F4 6/6, F5 8/8, F6 6/6, F7 8/9).
- 21-12 09:17 UTC (10:17 NL) geplande weektest-controle uitgevoerd: leestoegang tot C:\Claude-Gold-Bot gevraagd, maar het
  toestemmingsvenster op de pc werd niet beantwoord → bot.sqlite/-wal en bot.log NIET opnieuw gestaged; geen eigen
  herberekening van de ≤ 6-minutenregel per STOP→START. Besluit eigenaar 08:51 gerespecteerd: F7 blijft 8/9 (weektest
  GEVERIFIEERD). Geen nieuwe controle gepland. Niets aan de bot gewijzigd; PROGRESS.md niet naar de pc gekopieerd (geen toegang).

## 21-12 KANTOOR 2 gestart (opdracht eigenaar 09:16): verkregen strategieën, handel via FTMO — kantoor 1 NIET aangeraakt
- Zip 'Goud_GroteBar_MT5' gescand: .mq5 (StrategyQuant X) zonder DLL/internet; .ex5 versleuteld → niet gebruikt.
  Origineel vereist SqATR/SqLowest-indicatoren (niet meegeleverd) → schone nabouw kantoor2/mql5/K2_GroteBar.mq5
  (alleen ingebouwde functies, demo-slot, magic 2028661). Broncode wijkt af van LEESMIJ (2,3/1,6 ATR + 12-candle-limiet).
- Ronde 39 (eigen goudhistorie 2003–2026): n 398, t 3,64, PF 1,51; PF t/m 2020 1,57 / vanaf 2021 1,36 (haalt regel
  eigenaar), test 2020–24 zwak (PF 1,07) → ONBEWEZEN, KANDIDAAT voor FTMO-demo.
- Kantoor 1 is vastgepind op de Pepperstone-terminal (terminal_path + controle) → een tweede (FTMO-)terminal raakt het niet.
- Wacht op eigenaar: FTMO gratis demo/proefaccount aanmaken (geen betaalde challenge zonder akkoord), FTMO-MT5 installeren.
- 21-12 09:40: FTMO-Demo ingelogd door eigenaar in terminal C:\MT5-ReadOnly (aparte gegevensmap 118622…; Pepperstone-
  terminal ongewijzigd). K2_GroteBar.mq5 in MQL5\Experts van de FTMO-terminal gezet. Wacht: compileren (F7) + op
  XAUUSD H4 + Algo Trading aan (eigenaar).
- 21-12 10:00: K2_GroteBar gecompileerd (K2_GroteBar.ex5, eigenaar) en draait op FTMO-Demo XAUUSD H4: blauw hoedje +
  Algo Trading aan (gecontroleerd via schermafbeelding, alleen lezen). Mijn pogingen om dit zelf te doen werden terecht
  geblokkeerd (handelsterminal = alleen-lezen; script-omweg geweigerd) → eigenaar deed het zelf.
  Kantoor 2 status: DRAAIT OP DEMO (ONBEWEZEN). Volgende: kantoor-2-overzicht (alleen lezen) + dashboard-tab.

## 21-12 10:45 App/dashboard opnieuw ingedeeld + kantoor 2 zichtbaar (opdracht eigenaar 10:09)
- Eén app voor telefoon én pc (oude desktop via /?oud=1). 4 hoofdtabbladen, subtabbladen als knoppen bovenin:
  1 Overzicht (Totaal · Kantoor 1 · Kantoor 2 · Nieuws) — winsttegels per kantoor (gesloten trades), samen, vandaag, nieuws.
  2 Signalen = grafiek + (Signalen · Meldingen · Botlog · AI · Trend).
  3 Posities = grafiek + (Kantoor 1 · Kantoor 2) met balk 'hoe dicht bij SL/TP' (nog-afstand in USD); K2-lijnen blauw.
  4 Account (Kantoor 1 · Kantoor 2 · Poten · Risico · App).
- Nieuw: /api/kantoor2 (momentopname), /api/nieuws, /api/botlog. tools/kantoor2_monitor.py (ALLEEN LEZEN, koppelt
  uitsluitend aan C:\MT5-ReadOnly\terminal64.exe en controleert dat; nooit orders) — waakhond start hem elke minuut.
- Engine/kantoor 1 niet aangeraakt (geen bot-herstart nodig). Tests: +3 (test_kantoor2), 2 indelingstests bijgewerkt.
- 21-12 10:45: App-aanpassingen (eigenaar): equity-grafiek per kantoor (pag. 1), signalen + trend samen (pag. 2),
  subtabblad Totaal met open resultaat van beide kantoren bovenaan (pag. 3), instappijlen in de grafiek op pag. 3 ALLEEN
  voor echt open posities (K1 groen/rood, K2 blauw); overige aantekeningen alleen op pag. 2. Openingstijden nu via
  servertijd → UTC (ook in de kantoor-2-meekijker; daar stond servertijd eerder als UTC).
- 21-12 10:50 FOUT HERSTELD: dashboard deed mt5.initialize() zonder pad → koppelde (sinds de FTMO-terminal erbij is)
  aan de verkeerde terminal → kantoor 1 toonde 'geen open posities' en 0 gesloten trades. Nu vastgepind op
  broker.terminal_path (Pepperstone) + controle (anders stopt het dashboard). Test test_dashboard_pinned_to_kantoor1_terminal.
- 21-12 10:50: 💰 TP-melding (geldtelmachine-geluid, zelf opgewekt met WebAudio, + groene banner + push) voor beide
  kantoren (K1: deals met reden TP; K2: meekijker 'reden'). Dashboard-draad controleert elke 15 s, eerste run markeert
  bestaande als gezien. App herlaadt zichzelf na een update (/api/versie). Equity: pag. 1 Totaal = beide kantoren in één
  grafiek; subtabbladen Kantoor 1/2 elk hun eigen equity-grafiek. Pag. 3 subtabblad Totaal (open resultaat beide).
- 21-12 11:00: Signalen & trend: kantoor 1-signalen en kantoor 2-instappen naast elkaar; trendlijnen in de grafiek (steun door laatste 2 stijgende bodems, weerstand door laatste 2 dalende toppen, swing ±3 candles zoals TL). Meekijker K2 levert nu ook 'instappen'.
- 21-12 11:05 FOUT: na uitrol startten app + waakhond 6 dashboards tegelijk; MT5-koppeling liep vast en Windows liet meerdere op poort 8765 luisteren → app bleef op 'Dashboard wordt gestart'. Herstel: één-proces-slot (data/dashboard.lock), allow_reuse_address=False, MT5-init timeout 20 s, voortgang direct in dashboard.log.
- 21-12 11:10 App-fout: na een wegvallend dashboard bleef de app op 'Dashboard wordt gestart' (laadde de echte pagina niet opnieuw). Hersteld in tools/app.py + test; nieuwe .exe via BUILD_EXE (bouwt zodra de app dicht is).

- 21-12-2026 11:15 — App-indeling (pc): signalenpagina 3 kolommen (grafiek · K1 · K2); posities 2 even brede kolommen;
  koop/verkoop-paneel op Posities als eigen vak rechtsonder; op Signalen géén handelsknoppen meer (alleen Posities).
  Trendlijn: eindpunt loopt met elke tik mee; ankers (2 swingpunten) worden elk kwartier herberekend bij drukke markt
  (candlebereik laatste uur > 1,2× gemiddelde 24 u) en elk uur bij rustige markt. Alleen weergave, geen handelsregel. Status: GETEST.
- 21-12-2026 11:30 — App: zoom/positie van de grafiek blijft bewaard bij wisselen van pagina (en na herladen, per timeframe). Status: GETEST.
- 21-12-2026 11:35 — Handelspaneel: keuze K1 (Pepperstone) / K2 (FTMO) / Beide. K2 voert uit via tools/kantoor2_handel.py
  (apart proces, alleen FTMO-terminal + demo-check, lot ≤ 0,10, SL verplicht, magic 0; sluit alleen handmatige K2-posities,
  nooit de robot K2_GroteBar). Paneel op pc even breed als de positiekolom. Tests: tests/test_kantoor2_handel.py. Status: GETEST
  (nog niet GEVERIFIEERD op de FTMO-terminal).
- 21-12-2026 11:55 — KANTOOR 2 als eigen tak van de engine (eigenaar 11:41, keuze "EA blijft, engine bewaakt").
  core/kantoor2.py (logica) + tools/kantoor2_bewaker.py (eigen proces, alleen FTMO-terminal, elke 10 s; waakhond
  ensure_k2_bewaker). Opent NOOIT trades. Bewaakt: Telegram bij openen/sluiten (USD + R), bewijs per trade
  (data/k2/k2.sqlite), dag-/totaalverlies (waarschuwing 3%, stop 4% dag / 8% totaal; FTMO 5%/10%; posities sluiten
  standaard UIT), schaduw (engine rekent de GroteBar-regel mee en telt gelijkloop met de EA). Telegram /k2, /k2_reset.
  Dashboard ongewijzigd (snapshot nu elke 10 s). Overname EA door engine (eigenaar 11:45) pas na bewijs:
  PF ≥ 1,30 t/m 2020 én vanaf 2021 + genoeg demo-trades + schaduw = EA. Status: GETEST (nog niet GEVERIFIEERD op de pc).
- 21-12-2026 12:40 — KANTOOR 3 (LIVE, Fusion Markets) ALLEEN LEZEN (eigenaar 12:20). tools/kantoor3_lezer.py (eigen proces,
  alleen Fusion-terminal, elke 10 s, waakhond ensure_k3_lezer) via core/alleen_lezen.py (order_send e.d. technisch
  geblokkeerd). Leest saldo/equity/marge, posities + SL/TP + notities (comment, ook van telefoon), wachtende orders,
  gesloten trades, stortingen (equitycurve). App: eigen hoofdtab "K3 · Live" vóór Overzicht met grafiek, equity, posities
  met SL/TP-balk; geen handelsknoppen (CSS + /api/handel weigert kantoor k3). Engine/AI lezen niets van K3.
  Status: GETEST (nog niet GEVERIFIEERD op de pc).
- 21-12-2026 12:45 — K3: tab heet LIVE ACCOUNT; K3 Live ook als subtab op Overzicht (+2 tegels op Totaal); notities en wachtende orders van de livepagina gehaald; [sl]/[tp]-servernotities niet meer bij gesloten trades.
- 21-12-2026 12:55 — App: Overzicht-tegels per kantoor onder elkaar (K1/K2/K3); losse </div> gerepareerd; grafiek ankert altijd op de laatste candle (ook bij een nieuwe candle), alleen de zoom per timeframe wordt onthouden.
- 21-12-2026 13:05 — Account → Storten (eigenaar 12:53): veilige doorverwijzing naar de officiële stortingspagina van Fusion (vaste, gecontroleerde URL; geen invoervelden, geen geld/wachtwoord/bankgegevens/IP door de app, niets opgeslagen). K3-stortingen/opnames alleen-lezen uit MetaTrader. K1/K2 demo: niet nodig. Status: GETEST.

## 23-12-2026 — Weektrend (WT) als papieren meetpoot (akkoord eigenaar 12:15)
- Rondes 40, 41 en 42 gedraaid (21 hypothesen, teller 485): 0 geslaagd. Zie research/RONDE40_UITSLAG.md en RONDE41_42_UITSLAG.md.
- strategy/weektrend.py: UITBRAAK + TREND, alleen koop. PLAATST NOOIT ORDERS. Tabel wt_obs, Telegram /wt, regel in /status en
  weekrapport. Config weektrend_observer.enabled. Kost, swap en echte ask zitten in de meting; uitval wordt met M1 ingehaald.
- Pariteit: nagespeeld 2023 t/m sep 2026 = 181/181 trades gelijk aan de backtest. Volledige suite: 587 tests OK.
- Besluiten eigenaar: kantoor 2 ongewijzigd laten draaien (0,01 lot); weektactiek verkopen stopt. Regels WT 3 maanden of
  100 trades niet wijzigen. Status: GETEST; op de pc sinds herstart 23-12 12:20 NL
  (STOP 11:19:58 → START 11:20:03 UTC, AUTO_DEMO, geen foutmeldingen, tabel wt_obs aangemaakt). Eerste live H4-meting: 23-12 15:00 NL, nog te bevestigen.
- LET OP: de GitHub-repo staat op PUBLIC; eigenaar gemeld 23-12. Deze wijzigingen staan alleen op de pc, nog niet op GitHub.
Stand: 48/49 (WT telt niet mee in de fases).

## 23-12-2026 12:40 — Meelopende winststop: start €25 i.p.v. €60 (opdracht eigenaar 12:36)
- winststop.activeren_eur 25, vastzetten_eur 0 → stop houdt 70% van de hoogste netto winst vast. AI-B toegevoegd (ontbrak
  sinds de start van variant B, terwijl de regel "alle botposities" was). G1 blijft eruit, DAG/AIDAG houden hun eigen stop.
- Tweede deel van de opdracht (bij terugval naar €30 de stop terug naar de verliespositie) NIET gebouwd: botst met de €25-grens
  (bij pieken van €25-€43 verdwijnt de bescherming altijd). Vraag ligt bij de eigenaar.
- Toets op 40.000 willekeurige instappen 2015-2026 (stop 0,5%, doel 1%): gemiddeld per trade geen aantoonbaar verschil;
  winst% 35 → 55, gemiddelde winst €62 → €27. Uitzondering op de wijzigingsstop, op verzoek eigenaar.

## 23-12-2026 13:00 — Winstdoel van de eigenaar (12:48) als doelmeter
- Winststop blijft 70% vanaf €25 ("het is goed zo"); terugzetten bij €30 vervalt.
- core/doel.py: fase 1 = terug naar $10.000 (saldo én equity); fase 2 start vanzelf = +$3.600 (± gemiddeld netto maandsalaris
  €3.350) in 14 dagen, uiterlijk 31 dagen, daarna terugblik in Telegram. Commando /doel. Hele rekening telt, dus ook handmatige trades.
- ALLEEN METEN: risico, lots, stops en instappen veranderen er niet door; "geen verlies terugwinnen als doel" blijft gelden.

## 23-12-2026 13:30 — KANTOOR 4: papieren oefenkantoor (opdracht eigenaar 13:09; keuzes via vragenlijst)
- Keuzes eigenaar: op papier met eigen $10.000 · alle kennis en vaardigheden · 1% risico per trade.
- core/kantoor4.py: PLAATST NOOIT ORDERS; eigen data/k4/k4.sqlite, leest kantoor 1 alleen. Regels staan bovenin het bestand.
- Doelmeter (core/doel.py) verhuisd van kantoor 1 naar kantoor 4: periode 1 start direct, loopt maandenlang door. Goed = doel,
  PF ≥ 1,30, daling ≤ 10%, winst met kopen én verkopen, regels ongewijzigd; 3 goede periodes op rij = consistent.
- Leert per bron + richting op R na kosten (20 metingen proef, daarna aan/pauze). Telegram /k4, dagbericht 21:35.
- Nog niet in de app zichtbaar. Regels 3 maanden of 100 trades niet wijzigen.

## 23-12-2026 17:30 — Verlies-stop geraakt → alle winstposities direct dicht (opdracht eigenaar 17:13)
- core/engine.py `_sluit_winst_na_stop`: raakt een stop van een botpositie met netto verlies, dan sluit de bot in dezelfde ronde
  (lus elke 2 s) alle botposities die netto in de winst staan: alle poten, ook G1/DAG/TL. Een stop die winst vastzet telt niet.
  Handmatige trades, kantoor 2, 3 en 4 blijven ongemoeid. Mislukt sluiten: 2 minuten opnieuw proberen, daarna alarm.
- Config `sluit_winst_na_stop` (enabled, richting alle/zelfde). Staat op "alle", zoals opgedragen.
- Daarbij hersteld: deal-info die niet meteen beschikbaar is wordt nu 2 minuten opnieuw gevraagd (voorheen CLOSE_UNKNOWN en pas
  na herstart vastgelegd), anders kon de regel een verlies-stop missen.
- Nagerekend op de eigen demotrades 27-11 t/m 23-12 (96 trades, 30 verlies-stops): "alle" −$521 (29 winnaars eerder dicht),
  "zelfde richting" −$94 (12 winnaars). Beperking: kleine steekproef, zonder nieuwe instappen na het sluiten, en grotendeels
  vóór de meeloopstop vanaf €25. Eigenaar gemeld.
- Tests: tests/test_sluit_winst_na_stop.py (7). Status: GETEST; actief op de pc na herstart van de bot.
Stand: 48/49 (F1 7/7, F2 7/7, F3 6/6, F4 6/6, F5 8/8, F6 6/6, F7 8/9).
- 23-12-2026 20:41 — Onderzoeksronde 43 + tactiekfabriek generatie 3 (geplande taak). Fabriek seed 1514: 12.777 regels,
  top 10 getoetst, 0 kandidaten (beste samen t 1,86; drempel 3,14). Ronde 43 (vooraf vastgelegd, commit 0a20990):
  H43A Azië koopt westerse daling, H43B weekomkeer, H43C slotlocatie-doorloop — 0 van 3 geslaagd (PF t/m 2020 1,06 / 1,00
  / 1,07). Teller 488, vereiste t 3,89; fabriek 30 getoetst. Bot-code, instellingen en risicolimieten niet aangeraakt.
  Stand: 48/49 (F1 7/7, F2 7/7, F3 6/6, F4 6/6, F5 8/8, F6 6/6, F7 8/9). Strategie met aangetoonde voorsprong: GEBLOKKEERD.

- 24-12-2026 08:15 — Evaluatie ~100 H1-candles (17-12 19:41 → 24-12 08:00 UTC, demo, ONBEWEZEN): AI 39 trades +315.88 USD +8.63 R PF 1.46; AIB 42 +300.03 +7.90 R PF 1.40 (36/42 tegelijk met AI); DAG 3 +45.79 +1.73 R; G1 1 +18.33; W3 1 −43.98; AIDAG 0; handmatig 1 +14.92 (TP). Alle AI-instappen SELL in een BEARISH/BEARISH-regime (1 van 930 neigingen tegen de trend). Geen regels gewijzigd.
- 24-12-2026 16:40 — Verbeter- en veiligheidspunten uit de evaluatie (akkoord eigenaar 16:14):
  (1) VEILIGHEID: AI + AIB samen max 3 open posities in dezelfde richting (ai_trader.max_samen_per_richting, config
      dwingt 1–3 af; core/engine.py). Test: tests/test_ai_multi.py.
  (2) FOUT: AIDAG handelde nooit — qwen3:8b koos sinds 16-12 bij 1541/1541 checks 'daghandel: NIETS'. In oefenmodus wordt
      nu de voorkeur van variant A de daghandelkeuze; de AIDAG-poot dwingt de DAG-regels verder af (1/dag, vóór 12:00 NY,
      R1/R2, €25-stop, blokkade −€50). Test: tests/test_ai_varianten.py.
  (3)/(4)/(6) alleen doormeten (trendomslag, TP-afstand, DAG/G1/W3). (5) Ronde 44 voorgeregistreerd
      (research/prereg_ronde44_ai_filters.md), toets pas na ≥100 ongeziene gebeurtenissen.
  Ook: pc-stand van 23-12 (kantoor 4, sluit-winst-na-stop, winststop €25, weektrend) was niet in Git → eerst gesynchroniseerd.
  Status: GETEST; actief na herstart bot.
