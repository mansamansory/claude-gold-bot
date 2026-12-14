# Deelnemen aan de Claude Gold Bot — wat wordt er gedeeld?

Deze bot is een niet-commercieel hobbyproject. Wie meedoet, helpt de strategieën sneller te beoordelen: meer
trades betekent sneller bewijs of iets werkt of niet. Meedoen is **vrijwillig en staat standaard UIT**.

## Aanzetten en uitzetten
- In Telegram, bij je **eigen** bot: `/deelnemen aan`, `/deelnemen uit`, `/deelnemen` (status en wat er gedeeld wordt).
- Je hebt een uitnodiging nodig in het Tailscale-netwerk van de beheerder. Zonder dat gaat er niets weg.

## Wat wordt WEL gedeeld (elke 15 minuten, alleen nieuwe gegevens)
- Gesloten trades van de bot: koop/verkoop, welke strategie (G1, W3, R), tijden, resultaat **in R en in % van de
  prijs**, sluitreden (SL/TP/bot).
- Signalen met reden en afloop; schaduwmetingen van de leerlus; trendomslagen.
- Je handmatige goudtrades in R/% met context (sessie, trend) en je eigen notitie (`/trade …`).
- Waarschuwingen en fouten van de bot (getallen van 6 of meer cijfers worden weggelaten).
- App-versie, strategienaam, risico-instelling in %, brokernaam, demo/live-modus.
- Een anonieme deelnemercode (willekeurig, staat in `data/deelnemer_code`).

## Wat wordt NOOIT gedeeld
Wachtwoorden, Telegram-tokens, `config/secrets.env`, je accountnummer, saldo, equity of winst/verlies in geld,
nieuwskoppen en je naam.

## Wat de beheerder terug kan doen
Alleen een **nieuwe versie aanbieden**: je krijgt een Telegram-bericht. Er verandert niets aan jouw bot tot je de
update zelf installeert. De hoofd-engine kan geen orders plaatsen, geen instellingen wijzigen en geen code op jouw
pc uitvoeren.

## Verwijderen
Zet deelnemen uit en geef je deelnemercode door aan de beheerder; die verwijdert dan al je gegevens uit de hub.

## Belangrijk
- Gebruik alleen een **demo-account**. Live handelen is in deze versie technisch geblokkeerd.
- Dit is geen beleggingsadvies. Alle strategieën zijn ONBEWEZEN tot de toets anders zegt.
- Iedereen draait dezelfde strategieën op dezelfde markt: jullie bottrades lijken daardoor sterk op elkaar. De
  grootste meerwaarde zit in verschillen in uitvoering (spread, slippage, uitval) en in jullie handmatige trades.
