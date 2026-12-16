# Handleiding — CLAUDE GOLD BOT V1.0

Deze handleiding is voor dagelijks gebruik. Technische details staan in README.md en PROGRESS.md.

## 0. Installeren (deelnemers) — in 3 klikken

1. Pak de zip uit naar `C:\Claude-Gold-Bot` en dubbelklik **Claude Gold Bot.exe** (Windows-waarschuwing: *Meer info →
   Toch uitvoeren*). Vink aan dat je alleen een demo-account gebruikt.
2. **MetaTrader 5** (verplicht): klik *MetaTrader 5 downloaden* (officiële pagina van MetaQuotes), installeer en open
   het één keer. De hulp vindt `terminal64.exe` zelf (Program Files of `%APPDATA%\MetaQuotes\Terminal`); zo niet: klik
   *Opnieuw zoeken* of *Kies…*. Vul loginnummer, wachtwoord en server van je **demo**-account in en klik
   *Test verbinding*. Een live-account wordt geweigerd.
3. **Telegram** (optioneel): koppel je eigen bot via @BotFather, of klik **Later instellen**. Zonder Telegram werkt de
   bot gewoon; aan/uit doe je met de knoppen in de app. Later koppelen: app → *Instellingen*.
4. **AI-trader** (optioneel): **Installeren (±5 GB, eenmalig)** installeert het gratis programma Ollama op de
   achtergrond; **Overslaan** zet de AI-trader uit (`ai_trader.enabled = false`). Later aanzetten: *Instellingen*.
5. **Afronden**: deelnemen (standaard UIT), waakhond en *automatisch starten met Windows*. Na *Opslaan en starten*
   start de bot en opent het dashboard vanzelf.

## 1. Wat de bot doet

De bot volgt de goudprijs (XAUUSD) via MetaTrader 5 bij Pepperstone en beslist elke minuut opnieuw.
Hij meldt alles via Telegram (@claudegold_bot).

| Modus | Wat er gebeurt |
|---|---|
| READ_ONLY | alleen analyseren en vastleggen |
| SIGNAL_ONLY (nu actief) | signalen naar Telegram, **nooit orders** |
| AUTO_DEMO | zelf handelen, alleen op een demo-account |
| AUTO_LIVE | technisch geblokkeerd in v1.0 |

De modus staat in `config\settings.json` bij `"mode"`. Verander die alleen na overleg.

## 2. Starten en stoppen

| Actie | Hoe |
|---|---|
| Starten | dubbelklik **START_BOT.bat**. MT5 mag dicht zijn; de bot start de Pepperstone-terminal zelf |
| Stoppen | dubbelklik **STOP_BOT.bat**. De bot stopt binnen enkele seconden |
| Automatisch starten na herstart | eenmalig **AUTOSTART_INSTALL.bat** (verwijderen: AUTOSTART_REMOVE.bat) |

Laat het zwarte botvenster open staan. Het blijft meestal stil; dat is normaal.
Je ziet er alleen statuswissels in, plus een "heartbeat" één keer per uur.

## 3. Telegram-commando's

| Commando | Wat je krijgt |
|---|---|
| /status | marktstatus, modus, verbinding, klok |
| /price | actuele goudprijs en spread |
| /balance | saldo en equity |
| /positions | open botposities |
| /performance | resultaten van alle trades |
| /report | dagrapport |
| /week | weekrapport (komt ook vanzelf elke zondag 18:00) |
| /s1 | stand van de S1-observatie |
| /dag | daghandel (DAG): instapvariant, vandaag, opgeteld sinds vrijgave, geblokkeerd ja/nee |
| /dag_vrijgeven | DAG weer vrijgeven na de blokkade (−€50 opgeteld) |
| /aidag | eigen AI-daghandelpositie (AIDAG): vandaag, opgeteld sinds vrijgave, geblokkeerd ja/nee, keuzes van de AI |
| /aidag_vrijgeven | AIDAG weer vrijgeven na de blokkade (−€50 opgeteld); teller begint opnieuw bij €0 |
| /testknop | testbericht met knoppen — een tik plaatst GEEN order |
| /btc | BTC-EUR-analyse nu: advies (BUY/SELL/HOLD), stop-loss, take-profit, steun/weerstand (informatief) |
| /news | nieuwsbriefing goud en USD |
| /strategy | actieve strategie |
| /mode | huidige modus |
| /pause | geen nieuwe trades/signalen |
| /resume | weer hervatten |
| /stop + /confirm | automatische handel uitschakelen (blijft zo na herstart) |

Automatische berichten:
- start en stop van de bot;
- signalen (VOORGESTELD, INGEDIEND of UITGEVOERD);
- gesloten posities;
- storingen en herstel;
- de briefings om **07:30** en **21:30**;
- het weekrapport op **zondag 18:00**;
- **Knoppen bij XAUUSD-signalen** (alleen DEMO): onder elk signaal staan **✅ KOOP/VERKOOP nu (demo)** en **❌ Overslaan**. Eén tik plaatst direct een order in MT5 met de stop-loss en take-profit van het signaal. De knop is 5 minuten geldig. Op het moment van de tik controleert de bot alles opnieuw (demo-account, markt open, geen nieuws-blackout, max 1 positie, daglimiet, drawdown, pauze) en weigert als de prijs meer dan 0,25 R is weggelopen. Dubbel tikken geeft geen tweede order. S1- en BTC-meldingen hebben geen knoppen.
- **BTC-EUR** (alleen lezen, via openbare Bitvavo-koersen): een melding bij elk nieuw BUY/SELL-signaal met stop-loss en take-profit, een dagoverzicht om 08:00 en een melding als een signaal is afgesloten. Er wordt niets gekocht of verkocht; het model is ONBEWEZEN.
- **S1-observatie** (handelsdagen): ≈ 00:30 NL "zou nu kopen" en ≈ 03:00 NL het resultaat. Dit is alleen meten: er wordt GEEN order geplaatst.

Elke ochtend na 06:00 maakt de bot een kopie van zijn database in `data\backups` (de laatste 14 dagen blijven bewaard).

Berichten die tijdens een internetstoring niet aankomen, komen later binnen als "vertraagd bezorgd".

## 4. Signaal lezen

- **VOORGESTELD (geen order):** de bot ziet een kans, maar handelt niet (SIGNAL_ONLY).
- **INGEDIEND:** er is een order naar de broker verstuurd.
- **UITGEVOERD:** de broker bevestigde de order; de werkelijke prijs en het Order-ID staan erbij.
- **Nieuws:** het sentiment van de koppen en het volgende belangrijke USD-cijfer. Dit is alleen informatie; het sentiment stuurt nog geen beslissingen.

Rond belangrijke Amerikaanse cijfers, zoals CPI, NFP en FOMC, geeft de bot 30 minuten vóór tot 30 minuten erna **geen** signalen.

## 5. Wat te doen als…

| Situatie | Wat de bot doet | Wat jij doet |
|---|---|---|
| MT5 valt weg | start MT5 zelf opnieuw, meldt "VERBINDING HERSTELD" | niets |
| Internet valt weg | probeert opnieuw (na enkele pogingen elke 5 min), meldt herstel | niets; na 10+ min internet controleren |
| "VEILIGHEIDSSTOP" | geen nieuwe trades tot handmatige reset | Claude raadplegen; daarna `tools\reset_safety.py` |
| Weekend / dagelijkse pauze | status GESLOTEN, geen meldingen nodig | niets |
| Bot start niet ("lockbestand bezet") | er draait al een bot | het bestaande venster gebruiken |
| Iets onduidelijks | — | screenshot van venster en Telegram naar Claude |

## 6. Zodat de bot dagenlang kan draaien

1. Ga in Windows naar **Instellingen → Systeem → Energie** en zet de **slaapstand op "Nooit"**. Het scherm mag wel uit.
2. Ga naar **Instellingen → Windows Update → Geavanceerd → Actieve uren**. Stel die ruim in, of pauzeer updates tijdens een testweek.
3. Draai **AUTOSTART_INSTALL.bat**. Dan start de bot vanzelf wanneer je inlogt.

## 7. Onderzoeksbestanden (alleen lezen, plaatsen nooit orders)

| Bestand | Wat het doet |
|---|---|
| EXPORT_SPREAD.bat | spread per minuut (180 dagen), voor de kosten van kandidaat S1 |
| EXPORT_BTC.bat | openbare BTC-EUR-koersen van Bitvavo (geen account nodig) voor bitcoin-onderzoek |
| FIND_CRYPTO.bat | kijkt of de broker bitcoin aanbiedt |
| EXPORT_METALS.bat | 4-uurs- en daghistorie van zilver en platina, om S1 op andere markten te toetsen |
| `tools\import_external.py` | zet gedownloade data (bijv. Dukascopy) om; daarna toetst Claude S1 op die onafhankelijke data |
4. Laat de pc **ingelogd** staan. Na een herstart die op het inlogscherm blijft hangen, start de bot pas als jij inlogt.

## 7. Veiligheid

- Wachtwoorden en het Telegram-token staan **alleen** in `config\secrets.env`. Dat bestand gaat nooit naar GitHub.
- Stuur geheimen nooit in een chat. Gebeurt het toch: vraag bij BotFather met `/revoke` een nieuw token aan en wijzig het demo-wachtwoord.
- De bot raakt alleen posities aan met zijn eigen magic number (26112601). Handmatige trades en de terminals van andere projecten blijven ongemoeid.
- Elke positie heeft een stop-loss bij de broker. Die blijft werken als de pc of de bot uitvalt.

## 8. Handige hulpmiddelen

| Bestand | Doel |
|---|---|
| CHECK_CONNECTION.bat | test MT5, tijd en Telegram (geen orders) |
| NEWS_TEST.bat | test de nieuwsbronnen en stuurt een briefing |
| EXPORT_HISTORY.bat | haalt goudhistorie op voor backtests |
| EXPORT_MARKETS.bat | haalt historie van andere markten op |
| DEMO_TRADE_TEST.bat | één gecontroleerde demotrade (typ **JA**) |
| INSTALL.bat | (her)installatie |


## 9. Nieuw in versie 1.3.0 (16-12-2026)
- **Actuele trend, elke tick:** de bot haalt álle koersticks binnen (tijdstempel tot op de milliseconde) en toont per
  1 min / 5 min / 15 min / 1 uur / 4 uur of de markt OP, NEER of VLAK gaat. Paneel 'Actuele trend' op het dashboard.
- **AI kijkt naar kopen én verkopen:** bij elk besluit een koopscore en een verkoopscore; de sterkste kant wint.
  Na 3 stops op rij in één richting gaat alleen die richting 4 uur dicht.
- **Oefenarena:** de bot oefent 24/7 met papieren trades op de live koers (geen echte orders): vrije spelers plus
  varianten van S1, G1, W3 en R. Elke 4 uur vallen de zwakste af. Een speler die goed scoort wordt 'kandidaat' en pas
  beoordeeld op de 30 trades daarna. Niets gaat automatisch echt handelen. Paneel 'Oefenarena' + dagrapport 22:00.
- **Extra veiligheid:** vóór elke order controleert de bot of het écht het demo-account is; botposities zonder
  stop-loss krijgen automatisch hun stop terug (handmatige trades worden nooit aangeraakt); na een herstart worden
  posities die intussen sloten alsnog geboekt; slippage en gedeeltelijke uitvoeringen worden gemeten (/bewijs).
- **Grafiek:** uitgezoomd alleen de pijltjes/tekens, tekst verschijnt bij inzoomen.

## 10. Daghandel (poot DAG, 16-12-2026) — ONBEWEZEN
- Eén positie per handelsdag in de richting van de dagtrend (D1: slot > EMA20 > EMA50 = kopen, spiegelbeeld =
  verkopen, anders niets). Instapmoment: `daghandel.instap` (nu `londen_azie`: 03:00 NY, alleen als de nacht sinds
  18:00 NY dezelfde kant op ging). Uit uiterlijk 16:50 NY.
- Vast 0,01 lot; stop = €25 verlies inclusief kosten; geen vast doel. Vanaf +€25 winst loopt de stop mee (eerst
  break-even), daaronder blijft hij staan.
- Opgeteld −€50 sinds de laatste vrijgave → DAG stopt (melding) tot jij **/dag_vrijgeven** stuurt. Stand: **/dag**.
- Draait op de demo én in de oefenarena (alle 5 instapmomenten op papier). Backtest: 0 van 5 varianten geslaagd —
  dit is een experiment, geen bewezen tactiek. Alle regels: docs/DAGHANDEL_REGELS.md.
- **Eigen AI-daghandelpositie (poot AIDAG, besluit 16-12 16:22) — ONBEWEZEN:** naast zijn gewone trades kiest de AI
  één keer per handelsdag zelf moment en richting voor één daghandelpositie met precies de DAG-regels (0,01 lot,
  €25-stop incl. kosten, meeloop vanaf +€25, uit 16:50 NY). Instap alleen vóór 12:00 NY, in de richting van zijn
  sterkste score en volgens R1/R2. Eigen blokkade bij −€50 opgeteld: **/aidag_vrijgeven**. Stand: **/aidag**.
  Apart gemeten in /bewijs (regel 'AI-daghandel (AIDAG)'), het dashboard en de grafiek 'Winst & verlies sinds start'.

## 11. Nieuw in versie 1.4.0 (16-12-2026)
- **Installeren in 3 klikken:** MetaTrader 5 downloaden + automatisch vinden + inloggen (alleen demo), Telegram
  optioneel ('Later instellen'), AI-trader optioneel ('Installeren' of 'Overslaan'). Zie §0.
- In het deelpakket staat de AI-trader standaard UIT tot je hem in de installatiehulp kiest. Bij een update blijft
  jouw eigen keuze (AI aan/uit) staan.

## 12. AI-aantekeningen in MT5 zelf (16-12-2026)
De bot schrijft de aantekeningen van de AI elke 15 seconden naar de gedeelde MT5-map en zet bij de start de
indicator **ClaudeGoldBot_AI** klaar in `MQL5\Indicators`. De indicator kan alleen tekenen: hij handelt nooit.
Eenmalig in MT5:
1. Open MetaEditor (F4 in MT5). Open links onder *Indicators* het bestand **ClaudeGoldBot_AI.mq5** en druk op
   **Compileren** (F7). Onderin moet "0 errors" staan.
2. Ga terug naar MT5. Klik in de Navigator met rechts op *Indicatoren* en kies **Vernieuwen**.
3. Sleep **ClaudeGoldBot_AI** op je XAUUSD-grafiek en klik OK.
Je ziet dan paarse pijltjes (voorstellen), rondjes (AI doet niets, hooguit 1 per uur), stippellijnen voor het
AI-plan (instap/SL/TP) en linksonder een kader met de laatste notities. Tekst bij de markeringen verschijnt als je
inzoomt; ga met de muis op een markering staan voor de volledige notitie.

## 13. Nieuw in versie 1.5.0 (16-12-2026)
- **AI-aantekeningen in de grafiek** (dashboard en telefoon): paarse pijltjes voor voorstellen, rondjes als de AI niets
  doet (max. 1 per uur), zijn korte notitie ('wat ik zie, waar ik op wacht'), stippellijnen voor zijn plan
  (instap/SL/TP) en een paneel 'AI-aantekeningen'. Aan/uit met het vinkje 'AI-aantekeningen'.
- **Dezelfde aantekeningen in MT5** via de indicator ClaudeGoldBot_AI (zie §12; eenmalig compileren en op de grafiek slepen).
- **Minder onnodige blokkades voor de AI:** geen afkoelpauze meer na een stop (30 min tussen instappen blijft) en een
  richting gaat na 3 stops op rij 1 uur dicht in plaats van 4 uur. Risico- en dagstopregels zijn ongewijzigd.

## Dashboard op je telefoon (veilig, via Tailscale)

Het dashboard is standaard alleen op de pc zelf te openen. Voor de telefoon gebruiken we **Tailscale**: een gratis
privé-netwerk tussen jouw eigen apparaten (versleuteld). Er komt niets open te staan op internet.

1. Maak een gratis Tailscale-account (persoonlijk gebruik is gratis) en installeer Tailscale op de **pc** en op je
   **telefoon** (App Store / Play Store). Log op beide in met hetzelfde account.
2. Dubbelklik op de pc op **DASHBOARD_WACHTWOORD.bat** en kies een wachtwoord van minstens 10 tekens.
   Alleen een versleutelde versie wordt opgeslagen in `config/secrets.env` (gaat nooit naar GitHub).
3. Zet in `config/settings.json` bij `"dashboard"` de waarde `"remote": true` (of vraag Claude dat te doen).
4. Start **DASHBOARD.bat**. Windows kan vragen of Python netwerktoegang mag krijgen: kies alleen **Privé netwerken**.
5. Open op je telefoon (met Tailscale aan) `http://<naam-van-je-pc>:8765` — de naam staat in de Tailscale-app.
   Log in met je wachtwoord.

Beveiliging: alleen de pc zelf en apparaten in jouw Tailscale-netwerk worden toegelaten (andere wifi-apparaten en
internet worden geweigerd), wachtwoord met versleutelde opslag, sessie van 12 uur, na 5 foute pogingen 15 minuten
blokkade. Het dashboard blijft **alleen lezen**: ook ingelogd kan niemand handelen of instellingen wijzigen.
