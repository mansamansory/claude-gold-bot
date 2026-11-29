# CLAUDE GOLD BOT V1.0

Automatische XAUUSD-tradingbot voor MetaTrader 5 met Telegram-bediening.
**EENVOUDIG • STABIEL • BETROUWBAAR.** Versie 1.0 handelt uitsluitend op een demo-account.

## Architectuur (één primaire keuze)

Python-bot op Windows ↔ officiële `MetaTrader5`-package ↔ MT5-terminal ↔ broker.
Telegram via de Bot API (standaardbibliotheek), opslag in SQLite. Geen servers, geen frameworks.

Waarom Python en geen MQL5 EA: Telegram, SQLite, backtests en later ML zijn in Python eenvoudig
en testbaar zonder MT5. De betrouwbaarheid van orderuitvoering komt van de broker-side SL/TP,
die ook blijven werken als de bot, de pc of Telegram uitvalt.

```
config/    settings.json (instellingen) + secrets.env (geheimen, niet in Git)
core/      timeutil (ENIGE tijdmodule), engine (hoofdlus), market, metrics, lock, logger
mt5/       base (broker-interface), mt5_adapter (echt), sim_adapter (tests)
strategy/  indicatoren + EMA_TREND_PULLBACK_V1
risk/      positiegrootte en limieten
telegram/  client (verzenden/commando's) + berichtopmaak
backtest/  chronologische backtest met dezelfde strategie/risico-code
tools/     check_connection, telegram_setup, export_history, reset_safety
tests/     unittests (draaien overal, ook zonder MT5)
```

## Tijd

Alles intern UTC. Nederlandse tijd (Europe/Amsterdam, automatische zomer-/wintertijd) alleen in
Telegram en rapporten. Het verschil tussen MT5-tijdstempels en UTC wordt **gemeten** uit verse
ticks (`ServerClock`), nooit hardcoded. Zolang dat niet 3x consistent gemeten is, handelt de bot niet.
Voorwaarde: Windows-klok gesynchroniseerd (Instellingen → Tijd en taal → Nu synchroniseren).

## Modi (config/settings.json → `mode`)

| Modus | Wat |
|---|---|
| READ_ONLY | Analyseert en registreert, geen berichten met signalen, geen orders |
| SIGNAL_ONLY | Signalen via Telegram, geen orders |
| AUTO_DEMO | Opent/beheert/sluit trades — alleen als MT5 meldt dat het account DEMO is |
| AUTO_LIVE | Technisch geblokkeerd in v1.0 |

## Installatie op Windows (eenmalig, ±15 minuten)

1. Installeer **Python 3.11+** (python.org, vink *Add to PATH* aan) en de **MT5-terminal** van je broker.
2. Open in MT5 je demo-account; zet **Algo Trading** aan (knop in de werkbalk).
3. Zet deze map in `C:\Claude-Gold-Bot` en dubbelklik **INSTALL.bat**. Vul in Kladblok je demo-login in.
4. Telegram: maak bij **@BotFather** een nieuwe bot → token in `secrets.env` → stuur je bot `/start`
   → dubbelklik **TELEGRAM_SETUP.bat** → zet de getoonde CHAT_ID/USER_ID in `secrets.env`.
5. Dubbelklik **CHECK_CONNECTION.bat** (tijdens markturen). Stuur het rapport uit `reports\` naar Claude.
6. **START_BOT.bat** start de bot, **STOP_BOT.bat** stopt hem netjes.

## Telegram-commando's

`/status /price /balance /positions /performance /report /week /s1 /btc /news /strategy /mode /pause /resume /stop /help`
Alleen jouw geautoriseerde account wordt geaccepteerd. `/stop` vraagt bevestiging met `/confirm`.
Een veiligheidsstop kan bewust niet via Telegram worden opgeheven (`tools\reset_safety.py`).

## Ontwikkelen

```
python -m unittest discover -s tests -t .
python -m backtest.engine data/history_XAUUSD_M1.csv
```

**Waarschuwing:** CFD's op goud zijn hefboomproducten. Een stop-loss garandeert geen maximale
verliesprijs (gaps/slippage). Backtest- of demoresultaten zijn geen garantie voor de toekomst.
