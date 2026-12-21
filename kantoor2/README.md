# KANTOOR 2 — verkregen strategieën, handel via FTMO (DEMO)

Gescheiden van kantoor 1 (eigen onderzoek, Pepperstone). Kantoor 1 is vastgepind op de Pepperstone-terminal
(config terminal_path + controle in mt5_adapter.py); kantoor 2 krijgt een EIGEN MT5-installatie (FTMO).

| onderdeel | kantoor 1 | kantoor 2 |
|---|---|---|
| broker | Pepperstone demo 62160924 | FTMO demo/gratis proef (nog aan te maken door eigenaar) |
| terminal | C:\Program Files\Pepperstone MetaTrader 5 | aparte FTMO-installatie |
| handel | Python-bot (engine) | EA in MT5 (K2_GroteBar), magic 2028661 |
| geheimen | config/secrets.env | NOOIT in Git; FTMO-inlog alleen in de FTMO-terminal |

## Strategie 1: Groot-bar-koop (bron: Goud_GroteBar_2028661, StrategyQuant X)
- bron_*.mq5 / bron_LEESMIJ.txt = origineel (ter controle). Het meegeleverde .ex5 is versleuteld en NIET gebruikt.
- mql5/K2_GroteBar.mq5 = schone nabouw met alleen ingebouwde functies (origineel heeft SqATR/SqLowest nodig).
- Toets: research/ronde39_grotebar.py — status ONBEWEZEN (zie prereg ronde 39).

## Installatie (21-12-2026)
- FTMO-terminal: C:\MT5-ReadOnly (gegevensmap ...\MetaQuotes\Terminal\118622A1A5587A0782168B57592A15B3),
  ingelogd op FTMO-Demo (demo-account, hedging) door de eigenaar op 21-12 09:27.
- K2_GroteBar.mq5 geplaatst in MQL5\Experts van die terminal. Compileren + op XAUUSD H4 zetten: eigenaar.
