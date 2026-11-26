# ai/ — fase 6 (nog niet gestart)

Bewust leeg tot fase 4 (backtest op echte data) is afgerond. Plan:

1. Features uitsluitend uit afgeronde candles (geen look-ahead).
2. Doel: kwaliteit van signalen van de basisstrategie (Trade Quality Score), niet zelf handelen.
3. Compact lokaal model (bijv. gradient boosting / logistische regressie), chronologische
   train/validatie/test, inclusief transactiekosten.
4. Eerst observatiemodus: score wordt gelogd en in Telegram getoond, beïnvloedt GEEN orders.
5. Pas invloed op orders na aantoonbare meerwaarde buiten de trainingsperiode én jouw toestemming.

De AI mag nooit risicolimieten wijzigen, code aanpassen of zichzelf activeren.
