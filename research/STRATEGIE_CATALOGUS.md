# Strategie-catalogus — alles wat getest is (ook wat afviel)

Doel: elke geteste tactiek één keer vastleggen, zodat we weten wat niet werkt en niets dubbel testen.
Werkwijze per idee: regels vooraf vastleggen en committen → één run → oordeel volgens vooraf gekozen criteria.
Status: KANDIDAAT (wordt gevolgd) · VOLGLIJST (interessant, haalt criterium niet) · AFGEVALLEN.
Data goud: M1 dec-2024 t/m nov-2026 (Pepperstone), H4/D1 sinds 2006; vanaf 01-12 ook M1 2003-2026 (Forex Tester). Kosten 0,32 USD/oz per trade.

| Datum | Idee (bron) | Script / rapport | Uitkomst | Status |
|---|---|---|---|---|
| 27-11 | EMA-trend-pullback | backtest/ | −17,8% over 2 jaar | AFGEVALLEN |
| 27-11 | Smart Money Concepts (sweep+CHoCH+FVG) | backtest/ | PF 0,89 in ontwikkeling | AFGEVALLEN |
| 27-11 | Aziatische range-breakout | backtest/ | PF 0,96 in ontwikkeling | AFGEVALLEN |
| 27-11 | 12 candlepatronen (goud/zilver/S&P) | pattern_study | 2 kandidaten negatief in test | AFGEVALLEN |
| 27-11 | AI (gradient boosting, 25 kenmerken) | ml_study | walk-forward t 0,3 | AFGEVALLEN |
| 28-11 | S1: NY 17-21 u (server 00-04) koopblok | asia_session / s1_* | OOS t 5,05; handelbare regel +0,061 R t 2,01. Op 21 jaar M1 (s1_long, 06-12): −0,029 R, t −4,34, alle tijdvakken negatief; het 'blokeffect' zit vrijwel geheel in de eerste minuut na de dagelijkse heropening (biedprijs bij brede spread, niet handelbaar) | AFGEVALLEN op lange data (live-observatie loopt door t/m 22-02-2027) |
| 28-11 | Trendvolgen meerdere dagen (Donchian, momentum) | swing_study | alleen positief in goudhausse; swap eet het op | AFGEVALLEN |
| 29-11 | Turn-of-month, goud/zilver-ratio, S1 op zilver | edge_scan2 | geen voorsprong na kosten | AFGEVALLEN |
| 29-11 | Januari-effect | edge_scan2 | zwak, 20 waarnemingen | VOLGLIJST |
| 30-11 | Y1 NY-openingsuitbraak (YouTube/TradingView) | edge_scan3 | licht positief, niet significant; faalt op andere markten | AFGEVALLEN |
| 30-11 | Y2 Londen-sweep Azië, Y3 vorige-dag-sweep (CRT), Y4 4-uursrange-scalp, Y5 fix-short | edge_scan3 | geen haalt criterium | AFGEVALLEN |
| 30-11 | VasilyTrader V1–V4 (TradingView) | edge_scan4 | alleen goed in de hausse; V4 H4 zwak | AFGEVALLEN |
| 30-11 | BTC-EUR trend+RSI | btc_backtest | −0,20 R/signaal | ONBEWEZEN (informatief, read-only) |
| 30-11 | AI-filter op S1 | s1_ai_filter / ai_long | 2019-26 verschil t 1,39; 2004-16 buiten-steekproef blok +0,035% vs +0,008% (t 2,26, 12/13 jaar) maar op de handelbare S1-regel beide negatief (−0,021 / −0,038 R) | ONBEWEZEN (observatie na 11-12) |
| 01-12 | Methode eigenaar: H4-sweep + M15 (U1/U2) | owner_sweep | test −0,21 R | AFGEVALLEN |
| 01-12 | Martingale / bijkopen (video 'TWP Robot') V0–V3 | martingale_study | geen variant positief in test | AFGEVALLEN |
| 01-12 | Z1 VWAP + EMA-stack ('ChartCode', TradingView) | edge_scan5 | −0,13 R, PF 0,76 | AFGEVALLEN |
| 01-12 | Z2 RSI-extreem + EMA200 (TradingView 1-min scalp) | edge_scan5 | −0,18 R | AFGEVALLEN |
| 01-12 | Z3 Londen-killzone FVG ('TG Capital 90% win rate') | edge_scan5 | −0,21 R, winkans 31% (niet 90%) | AFGEVALLEN |
| 01-12 | Z4 Londen-openingsuur-uitbraak (Medium) | edge_scan5 | ontwikkeling −0,01 R; validatie +0,08; test +0,23 (t 1,58). Bevestiging op 2003-2024 (z4_confirm): −0,054 R, t −2,83, alle 3 tijdvakken negatief, zilver ook | AFGEVALLEN (01-12, toeval in 2025-26) |
| 01-12 | Z5 EMA 3/33 + RSI ('PTS Golden Edge') | edge_scan5 | −0,26 R, PF 0,65 | AFGEVALLEN |

| 02-12 | S1-dip: S1-melding, limiet 0,5·D lager, SL 1,25·D, TP 1·D, tot 11:59 server (methode eigenaar 02-12) | owner_s1dip | 2003-24: +0,023 R, t 1,18; 2018-24 −0,006; Pepperstone 2025-26 −0,085 | AFGEVALLEN |
| 02-12 | S1-hold: zelfde zonder dip | owner_s1dip | −0,034 R, t −3,56 | AFGEVALLEN |
| 06-12 | G1 weekend-hold: koop vr 21:00 server, verkoop ma 01:30 (handelen eigenaar 27-11) | edge_scan6 | 2003-14 +0,071%/weekend t 4,2 · 2015-19 +0,003% · 2020-24 +0,060% t 2,39 PF 1,71 · zilver +0,149% t 5,95 · Pepperstone 2025-26 +0,025% (t 0,3); robuust voor instap 18–23 u en uitstap 01:30–09:00 | KANDIDAAT (observatie G1 na akkoord) |
| 06-12 | G2 Azië-long 01:05–09:00 server | edge_scan6 | ontw +0,028% t 3,37, val +0,025%, test +0,007% (t 0,65), zilver −0,023% | AFGEVALLEN |
| 06-12 | G3 VS-uren-short 15:30–23:00 server | edge_scan6 | −0,023% / +0,003% / −0,018% | AFGEVALLEN |
| 06-12 | G4 terugval na extreme dag | edge_scan6 | −0,20% / −0,11% / −0,14% | AFGEVALLEN |
| 06-12 | G5 London-AM-fix-short | edge_scan6 | +0,008% (t 1,2) / −0,005% / −0,006% | AFGEVALLEN |
| 06-12 | R1 seizoen sep+nov (Baur 2013) | edge_scan7 | ontw +0,05%/dag t 0,8 · val −0,20% · test −0,12% | AFGEVALLEN |
| 06-12 | R2 12-maands tijdreeksmomentum (Moskowitz e.a.) | edge_scan7 | geen meerwaarde boven altijd-long (−0,01/−0,05/−0,04%) | AFGEVALLEN |
| 06-12 | R3 10-maands-gemiddelde trendfilter (Bartsch e.a.) | edge_scan7 | −0,03/−0,04/−0,06% t.o.v. altijd-long | AFGEVALLEN |
| 06-12 | R4 'Gold Friday anomaly' do-avond → vr-slot (TradingView) | edge_scan7 | ontw +0,125% t 2,48 (< 2,64) · val +0,063% · test +0,027% | AFGEVALLEN (net) |
| 06-12 | R5 Kerst-drift D−5..D+5 (Quantpedia 2025) | edge_scan7 | 22 vensters: ontw +0,97% t 1,64 · val +2,33% · test +1,82% · zilver +2,59% t 3,24 | VOLGLIJST (te weinig waarnemingen) |
| 06-12 | R6 Bollinger-terugkeer + SMA200 op H1 ('Gold Strategy v10') | edge_scan7 | −0,024 / +0,008 / −0,056% per trade | AFGEVALLEN |

| 06-12 | H1 vóór Amerikaanse beursfeestdag | edge_scan8 | ontw +0,027% t 0,3 · val +0,10% · test +0,20% t 2,26 · Pepperstone −0,13% | AFGEVALLEN |
| 06-12 | H2 vóór banenrapport (do-avond → vr 08:25 NY) | edge_scan8 | −0,086% / −0,076% / +0,006% | AFGEVALLEN |
| 06-12 | H3 maandag-gap-terugval | edge_scan8 | +0,016% t 0,3 / +0,031% / +0,076%; Pepperstone −0,40% | AFGEVALLEN |
| 06-12 | H4 binnen-dag-uitbraak D1 | edge_scan8 | ontw +0,175% t 3,22 · val +0,013% · test +0,073% (PF 1,24) · zilver −0,060% · Pepperstone +0,26% | VOLGLIJST (faalt alleen op zilver) |
| 06-12 | H5 kopen na 3 dalende dagen | edge_scan8 | +0,115% t 1,3 / −0,068% / −0,034% | AFGEVALLEN |
| 06-12 | Raster horizon (dag / 3 dagen / week) × richting (long/short) × regime (altijd / trend mee / tegen de trend), 18 cellen | edge_scan9 | geen enkele cel haalt het: beste ontwikkeling t 1,0; shorts in een dalend regime (SMA50<SMA200) verdienden zelfs in 2011-15 nauwelijks (+0,10%/3 dagen, t 0,8) — het regime-signaal is te traag | ALLE AFGEVALLEN |
| 06-12 | Methode eigenaar 'dubbele sweep': H1 hoog/laag (24 u) + 2e prik met hoger laag en lange wiek op M15/M5, SL onder 1e prik, TP 2,5R | owner_double_sweep | V1 M15: −0,04 / +0,15 / −0,14 R (885 trades, winst 30–41%); V2 M5: −0,10 / −0,23 / −0,05 R; V3 zonder 2e prik: −0,03 / +0,03 / −0,06 R; Pepperstone 2025-26 negatief | AFGEVALLEN (vertaling naar vaste regels; discretionaire inschatting eigenaar niet meetbaar) |
| 06-12 | F1 rondgetal-uitbraak M15 (TradingView 'TZ_Gold_Round_Levels') | edge_scan10 | +0,024 R t 1,4 / −0,003 / −0,008 R | AFGEVALLEN |
| 06-12 | F2 'Gold Power Hours' NY-ochtend SMA50+RSI, 1:3 (TradingView) | edge_scan10 | −0,13 R / +0,02 / −0,16 R | AFGEVALLEN |
| 06-12 | F3 NY-middernachtniveau (ForexFactory) | edge_scan10 | −0,13 / −0,20 / −0,22 R | AFGEVALLEN |
| 06-12 | F4 'Power of 3': Azië-sweep in Londen, terug naar andere kant (TradingView) | edge_scan10 | −0,12 / −0,06 / −0,09 R | AFGEVALLEN |
| 06-12 | F5 Londen-uitbraak met BE 1,5R / TP 2,5R (MQL5-blog) | edge_scan10 | +0,003 / +0,036 / +0,019 R; zilver −0,21 R | AFGEVALLEN |

| 08-12 | S1 Kerstdrift long 15-12 → eind december (23 jaar) | edge_scan_s | per jaar in ATR: ontw +0,27 t 0,63 · val +2,18 · test +1,09 (PF 6,7) · zilver +0,45; 15 van 23 jaar positief, 2015-2023 9 van 9 op één na | VOLGLIJST (te weinig jaren voor t 3,49) |
| 08-12 | S2 Januari-effect long eind dec → eind jan (23 jaar) | edge_scan_s | ontw +0,86 t 0,80 · val +3,65 · test +0,45 · zilver +1,12 t 2,79; 15 van 23 jaar positief | VOLGLIJST |
| 08-12 | S3 Y1 NY-openingsuitbraak, herkansing op 23 jaar | edge_scan_s | −0,033 R t −1,56 / +0,015 / −0,009 R (4.800 trades) · zilver −0,044 | AFGEVALLEN (definitief) |
| 08-12 | S4 V4 H4-pullback van steun, herkansing op 23 jaar | edge_scan_s | ontw +0,41 R t 2,70 (< 3,49) · val +0,00 · test +0,18 · zilver −0,11 | AFGEVALLEN (definitief) |

| 08-12 | T1 Intraday momentum: gisteren 13:30 → 13:00 NY voorspelt 13:00-13:30 (Baltussen e.a. 2021) | edge_scan_t | −0,020 R t −1,98 / −0,055 / −0,061 R t −4,9 · zilver −0,056 t −9,0 | AFGEVALLEN — bij goud eerder lichte omkeer, maar bruto maar +0,016 R tegen 0,042 R kosten: ook omgekeerd verliesgevend |
| 08-12 | T2 Eerste half uur COMEX → laatste half uur (Gao e.a. 2018) | edge_scan_t | −0,017 / −0,036 / −0,049 R · zilver −0,012 | AFGEVALLEN |
| 08-12 | T3 Connors RSI(2) D1 met SMA200/SMA5 | edge_scan_t | +0,07 R t 0,76 / −0,33 / −0,12 R · zilver −0,31 | AFGEVALLEN |
| 08-12 | T4 Maandwisseling: 3e-laatste dag → 1e dag (Seasonax) | edge_scan_t | +0,11 R t 1,18 / −0,14 / +0,20 R · zilver +0,04 | AFGEVALLEN (zwak, wisselvallig) |
| 08-12 | T5 NR7-uitbraak D1 (Crabel) | edge_scan_t | ontw +0,37 R t 2,80 (< 3,51) · val −0,05 · test +0,08 · zilver −0,03 | AFGEVALLEN (zelfde beeld als H4 binnen-dag-uitbraak: alleen sterk vóór 2015) |

| 08-12 | U1 Short COMEX-dagzitting 08:20-13:30 NY (Blose & Gondhalekar 2014/2018) | edge_scan_u | −0,14 R t −2,2 / −0,03 / −0,08 R · zilver −0,03 | AFGEVALLEN (het oude 'dag negatief'-effect is weg) |
| 08-12 | U2 Short westerse uren 03:00-16:55 NY (CBS-scriptie) | edge_scan_u | −0,007 / −0,005 / −0,016 R · zilver +0,009 | AFGEVALLEN (≈ 0) |
| 08-12 | U3 VWAP-2σ terugkeer M15 (TradingView RVWAP) | edge_scan_u | +0,013 / −0,10 / −0,04 R; short ≈ 0, long −0,07 · zilver +0,33 R t 14,7 (verdacht: waarschijnlijk bied-sprongen in dunne zilverdata) | AFGEVALLEN |
| 08-12 | U4 EMA20/50/200-pullback H1, short in daling / long in stijging (TradingView-ideeën) | edge_scan_u | −0,02 / −0,08 / −0,06 R; short −0,05, long −0,04 · zilver −0,08 | AFGEVALLEN |
| 08-12 | U5 Climax-candle omkeer M15 | edge_scan_u | −0,01 / −0,26 / −0,18 R; short −0,20 R t −5,0 · zilver −0,08 | AFGEVALLEN (shorten tegen een grote stijger kost juist geld) |

| 08-12 | V eigen bouw: 1.536 tijdregels (uur × duur × richting × filter) gezocht op 2003-14, top-5 getoetst op 2015-24 | own_build_v | beste: LONG 01:00 server 6 u: ongezien +0,034% t 5,0, zilver +0,05% t 4,9 — MAAR controle: instap 01:05 → +0,011%, 01:15 → +0,006%, 01:30 → +0,001% (t 0,2). Hele winst zit in de eerste minuten na de dagpauze = heropeningskoers (brede spread, vertekende eerste bied). Overige 4: ongezien ≈ 0 | AFGEVALLEN (meetartefact) |

| 08-12 | W1 Goud/zilver-ratio-regel (TradingView GSR-strategie) | edge_scan_w | +0,017 / +0,023 / +0,020 R per dag, t ≤ 0,6 | AFGEVALLEN (≈ 0) |
| 08-12 | W2 'Forecast-to-Fill' trend/momentum (arXiv 2511.08571, claimt Sharpe 2,9) | edge_scan_w | +0,16 / +0,01 / +0,14 R — slechter dan altijd-long (+0,08 / +0,07 / +0,10 R per dag-instap) · zilver +0,06 | AFGEVALLEN (geen meerwaarde boven kopen; geclaimde Sharpe niet terug te zien) |
| 08-12 | W3 Short maandag (Tully & Lucey 2005, Blose 2011), instap 15 min na heropening | edge_scan_w | ontw −0,005 R · val +0,062 (t 1,7) · test +0,070 (t 1,7, PF 1,37) · zilver +0,052 t 2,9 | VOLGLIJST (pas na 2014 en op zilver positief; spiegelbeeld van G1: weekendstijging, maandag teruggave) |

| 08-12 | X1 G1-weekend op zilver apart | edge_scan_x | zoals vastgelegd (swap 0,08%/nacht — te hoog geschat): −0,14 / −0,24 / −0,14%. Diagnose: bruto +0,17 / +0,07 / +0,17% (t 4,2 / 2,7 / 3,9); met swap 0,021%/nacht netto +0,04 / −0,06 / +0,04% | AFGEVALLEN — effect bestaat op zilver, maar spread + financiering eten het op; opnieuw bekijken met echte Pepperstone-spread zilver |
| 08-12 | X2 G1-weekend op platina (H4 2012-26) | edge_scan_x | −0,15 / −0,05 / −0,14% (kosten 0,15%) | AFGEVALLEN |
| 08-12 | X3 Short maandag op zilver / platina | edge_scan_x | zilver +0,08 / +0,09 / +0,02% (t ≤ 1,3); platina −0,06 / +0,12 / −0,11% | AFGEVALLEN |
| 08-12 | X4 US500 nachteffect (Pepperstone, 2 jaar, indicatief) | edge_scan_x | nacht −0,002%, dag −0,011% per dag na kosten/financiering | GEEN BESLUIT (te kort; lange data nodig) |

| 10-12 | Y1 trendvolgen TSMOM-12m, portefeuille 13 markten (7 FX, WTI, Brent, gas, goud, zilver, platina), 10% vol-doel, CFD-kosten + financiering | multi_market_y | Sharpe 0,16 / −0,31 / −0,44 (t/m 2014 / 2015-19 / 2020-24); zonder financiering 0,46 / 0,04 / −0,12 | AFGEVALLEN |
| 10-12 | Y2 MA50/200-kruising, zelfde portefeuille | multi_market_y | Sharpe 0,07 / −0,60 / −0,14 | AFGEVALLEN |
| 10-12 | Y3 Donchian 55/20 (turtle), zelfde portefeuille | multi_market_y | Sharpe 0,20 / −0,56 / −0,39; zonder financiering 0,43 / −0,29 / −0,16 | AFGEVALLEN |
| 10-12 | Ranglijst per markt (39 combinaties, beschrijvend) | multi_market_y | beste: Brent-Donchian (val 0,02 / test 0,27), NZD-TSMOM (−0,07 / 0,28), JPY-TSMOM (−0,17 / 0,35); géén markt 'sterk' (val én test ≥ 0,3) | GEEN WINNAAR |

| 13-12 | Z1 Short vóór COMEX first notice (doorrol-druk; WGC GoldHub) | edge_scan11 | −0,007 / +0,015 / +0,177 R · zilver −0,02 | AFGEVALLEN |
| 13-12 | Z2 Long na het doorrollen (FND−1 → FND+3) | edge_scan11 | −0,011 / +0,353 (t 1,4) / +0,097 R · zilver +0,07 | AFGEVALLEN (ontwikkeling 0) |
| 13-12 | Z3 Rebound na grote dagdaling (≤ −2 ATR) 2 dagen long | edge_scan11 | +0,10 (n 18) / −0,69 (n 3) / +0,26 (n 11) R · zilver −0,39 | AFGEVALLEN (te weinig gevallen, zilver negatief) |
| 13-12 | Z4 Verkopen in de rebound na grote daling | edge_scan11 | +0,09 (n 14) / n 1 / −0,22 (n 7) R | AFGEVALLEN |

Let op: Forex Tester-zilver bevat 25 foute minuten (jan-2011, prijzen tot 2.747); zilvercontroles vanaf 06-12 op opgeschoonde data (afwijking > 20% van mediaan verwijderd). G1-zilveruitslag ongewijzigd (+0,149%, t 5,95).

Nieuwe ideeën: voeg een regel toe met datum, bron en script; nooit regels achteraf bijstellen.

## REGIME_SWITCH_R_V1 — trendomslag H1 (EMA50/200, hysterese) — 14-12-2026 — NIET GESLAAGD (toch op demo, besluit eigenaar)
Vooraf vastgelegd: research/prereg_regime_r.md (commit ce76e9d vóór de run). Script research/regime_r.py.
R_basis (doel 2R): ontwikkeling +0,03R (n 333, t 0,4) · validatie −0,02R (n 147) · test +0,03R (n 141) · 2025-26 +0,14R
(n 51, info). Max daling 26,7R, langste verliesreeks 11. Varianten doel 1R en met D1-filter ook ±0R. Vereiste t 3,56.
Status: ONBEWEZEN; draait op demo als poot R met schaduwleerlus + automatische rem.
| 14-12 | 12A V1 VIX-angstpiek (≥ +20%) → goud long 5 dagen | ronde12_vix | ontw +0,34 R t 1,15 (n 45) · val −0,34 · test −0,65 · zilver test −1,24 | AFGEVALLEN |
| 14-12 | 12A V2 idem, alleen als goud die dag daalde (liquidatie-herstel) | ronde12_vix | ontw +0,69 t 1,55 (n 22) · val −0,91 · test +0,01 · zilver negatief | AFGEVALLEN (observatie, niet getoetst: na 2014 doet goud het ná angstpieken juist slechter dan altijd-long) |
| 14-12 | 12B H1 short rond London PM-fix 14:45→15:15 Londen | ronde12b_instap | ontw +0,011 R t 3,42 (n 2982) · val −0,003 · test −0,006 · zilver negatief | AFGEVALLEN — effect bestond t/m 2014 en verdween na de hervorming van de fix (elektronische LBMA-veiling, maart 2015) |
| 14-12 | 12B H2 short rond London AM-fix 10:15→10:45 Londen | ronde12b_instap | ontw −0,000 · val −0,009 (t −4,0) · test −0,002 · zilver ontw +0,011 t 5,6 maar val/test negatief | AFGEVALLEN |
| 14-12 | 12B H3 uur-van-de-week: 5 beste/slechtste uren gekozen op 2003-14, gehandeld 2015-24 | ronde12b_instap | val −0,004 · test +0,002 · samen t −0,32 · zilver samen t 1,97 | AFGEVALLEN — de 'beste uren' rond 17-18 NY zijn de dagpauze/heropening (koersartefact), niet handelbaar |
| 14-12 | 12C E1 NFP: richting 08:30→08:45 voortzetten tot 11:30 NY (264 officiële BLS-datums) | ronde12c_macro | ontw −0,013 R · val −0,035 · test −0,071 · zilver gemengd | AFGEVALLEN |
| 14-12 | 12C E2 CPI: zelfde regel op CPI-dagen | ronde12c_macro | ontw −0,115 R (t −3,7: eerder omkeer) · val −0,063 · test +0,028 · zilver gemengd | AFGEVALLEN — omkeer t/m 2014 duidelijk, daarna niet stabiel (niet vooraf gesteld, dus geen kandidaat) |
| 14-12 | Pakket G1+W3+kerst+januari samen (BESCHRIJVEND, niet onafhankelijk; telt niet als toets) | portfolio_watchlist | per trade in ATR: 2003-14 +0,039 (t 2,1) · 2015-19 +0,086 (t 2,8) · 2020-24 +0,079 (t 2,6) · 2025-26 −0,010; 19 van 24 jaren positief; diepste daling 15 ATR; G1/W3 vrijwel onafhankelijk (corr 0,02) | VOLGLIJST als pakket — sterkste samenhang tot nu toe, maar achteraf gekozen; bewijs moet uit de demo komen |
| 15-12 | Ronde 13 (eigenaar: BOS / zwakke candles): H13A BOS mee met H1-trend (M15, stop achter swing, 2R); H13B uitputting (candlekracht) + CHoCH-omslag (M15, 2R) | ronde13_structuur | H13A −0,013 / −0,019 / −0,038 R (n 963/316/347); H13B −0,040 / −0,034 / −0,097 R (n 1493/496/544); research = module 400/400 | AFGEVALLEN (geen voorsprong na kosten; blijft CONTEXT voor de AI en de winstbescherming) |
| 15-12 | Uitstapvarianten winst% vs verwachting (vraag eigenaar "63% → 100%"; 1500 willekeurige instappen 2024-25, informatief) | winrate_varianten | winst% 22–85% afhankelijk van uitstap, gem R steeds −0,02 … −0,05 (≈ kosten); €25/15% bescherming 74% / −0,018 R; doel 0,25R + stop 3R 85% / −0,022 R maar verlies −3R | INZICHT: uitstapregels verschuiven winst% maar maken geen geld; alleen instapvoorsprong doet dat |
| 15-12 | Meebewegende winststop (regel eigenaar: ≥€60 → stop +€50, daarna 70% van de piek) op G1/W3 zoals live + willekeurige instappen | winststop_effect | G1: +0,051 → +0,012 R/trade (verschil −0,039, t −3,2), winst% 51→58; W3: −0,006 → −0,024 (n.s.), winst% 43→71; willekeurig: +0,009 → −0,002 (n.s.), winst% 39→74 | INZICHT: regel verhoogt winst% overal, maar kost G1 aantoonbaar geld (G1-voorsprong zit in het vasthouden over het weekend) |
| 15-12 | Meerdere AI-posities (besluit eigenaar: max 5, samen max 6%, ook bijstappen om verlies terug te winnen) — 6819 instapvoorstellen zonder voorsprong 2024-25, met winststop; informatief | ai_meerdere_posities_effect | willekeurige richting: weken tot −15%-stop 1 pos 2,0 · max 5 1,9 · terugwinnen 2,0 · piramide 2,4; dagen < −5%: 23 / 65 / 52 / 35. 'Koppige' richting (85% zelfde, zoals de AI): 19,9 / 4,4 / 4,3 / 2,4 weken; dagen < −5%: 16 / 89 / 69 / 47 | INZICHT: stapelen maakt geen geld zonder instapvoorsprong; het versnelt verlies (koppig: −15% in ~4 weken i.p.v. ~20) en verdrievoudigt het aantal zware dagen. Terugwinnen-bijstappen ≈ even slecht als alles stapelen |
| 15-12 | Ronde 14 H14A AI-kernregel 'mee met het uurregime' (EMA50/200-hysterese), elk kwartier, stop 0,3%, doel 1,5× (wat de AI live doet) | ronde14_voorsprong | −0,025 R t −3,2 (n 25.123) / −0,021 / −0,022 R; LONG en SHORT beide negatief; bruto ≈ 0 (alleen kosten) | AFGEVALLEN — het trendlabel bevat geen richtingsinformatie; AI-prompt en werkboek aangepast |
| 15-12 | Ronde 14 H14B G1 met volatiliteitsschaling (Moreira & Muir) | ronde14_voorsprong | Sharpe gewoon → geschaald: 0,200 → 0,163 / 0,009 → −0,001 / 0,155 → 0,153; zilver ook lager | AFGEVALLEN — G1 blijft vaste omvang |
| 15-12 | Ronde 14 H14C W3 alleen na weekendstijging | ronde14_voorsprong | −0,025 R / −0,003 / +0,098 R; zilver +0,038. Observatie (niet vooraf gesteld, telt niet): W3 na een weekendDALING +0,072 R t 2,3 (n 453) | AFGEVALLEN — mechanisme 'teruggave' niet bevestigd; observatie mag alleen als nieuwe, getelde hypothese terugkomen |
| 15-12 | Ronde 14 H14D binnen-dag-uitbraak met tickvolume ≥ 1,5× normaal | ronde14_voorsprong | −0,063 R (n 40) / −0,064 / +0,334 (n 18); zilver −0,113. Zonder filter zoals H4 (+0,175 t 3,2 / +0,013 / +0,073) | AFGEVALLEN — volume maakt de uitbraak niet beter (filtert 90% weg) |
| 15-12 | Ronde 14 H14E goud volgt zilver (60-min divergentie z > 2) | ronde14_voorsprong | −0,007 / −0,008 / +0,009 R (n 1564/923/967) | AFGEVALLEN (≈ 0) |
| 15-12 | Ronde 15 H15A W3 na weekendDALING — herhaling op ongeziene data (observatie ronde 14) | ronde15 | zilver 2003-24 +0,077 R t 2,57 (n 436, PF 1,45) ✔ · goud kluis 2025-26 −0,005 R (n 46) ✘ | AFGEVALLEN volgens regel (kluis negatief, maar n 46 is klein). Loopt al live als schaduwvariant W3_na_gap_neer in de G1/W3-leerlus → voorstel komt vanzelf bij ≥ 30 metingen en t ≥ 2 |
| 15-12 | Ronde 15 H15B liquiditeitsschok in dunne uren (|60 min| > 3σ, 02-08 server) terugdraaien 2 u (Nagel 2012) | ronde15 | −0,002 / −0,029 / −0,010 % · zilver bruto +0,079 t 2,3 | AFGEVALLEN (goud ≈ 0) |
| 15-12 | Ronde 15 H15F Aziatische overreactie (> 0,5 ATR) keert om 09-16 server | ronde15 | +0,065 t 0,9 / −0,069 / +0,042 % · zilver +0,15 t 1,4 | AFGEVALLEN |
| — | IDEE (YouTube 'Dollar Flip'): dollar beweegt eerst, goud volgt — lead-lag EURUSD/DXY → goud | — | nog niet getest: lange EURUSD/DXY-M1-data nodig (Forex Tester) | IDEE |
| 15-12 | Ronde 16 H16A feestdagen-goudvraag (Chinees Nieuwjaar + Diwali + Eid, long 5 handelsdagen vóór; Quantpedia 08-2025) | ronde16 | niet gehaald (zie research/data/ronde16_resultaat.json) | AFGEVALLEN |
| 15-12 | Ronde 16 H16B idem alleen Azië (Nieuwjaar + Diwali) | ronde16 | +0,54% t 0,8 / +0,31% / −0,77% | AFGEVALLEN |
| 15-12 | Ronde 17 H17A goud/zilver-verhouding terugkeer (z ±2, 60 d, 5 dagen), goudbeen | ronde17 | +0,16% t 0,6 / −0,23% / −0,25%; zilverbeen −0,17% | AFGEVALLEN |
| 15-12 | Ronde 18 H18A Donchian-uitbraak M15 (20/10 kanaal, stop 2 ATR; MQL5 '1,321 gold strategies') | ronde18 | −0,030 R / −0,017 / −0,070 R (t −2,2); zilver −0,09 R | AFGEVALLEN — het MQL5-resultaat (2022-26) was tijdperk-gebonden (goudhausse) |
| 15-12 | Ronde 18 H18B long rond de Shanghai-goudveiling (SGE 10:15/14:15 Beijing, 2016-24) | ronde18 | −0,002% / −0,006% / −0,007% (t −2,3); placebo 2010-15 +0,003%; zilver +0,004% | AFGEVALLEN. Observatie (niet vooraf, telt niet): rond de veiling eerder lichte daling in 2022-24 |
| 15-12 | Ronde 19 tijdframe-raster: M5/M15/M30/H1/H4/D1 × momentum / range-positie / grote candle × mee/tegen (36 cellen, 4 candles vasthouden) | ronde19 | 0 van 36 geslaagd. M5–H1: beide richtingen negatief (= kosten; korte termijn is ruis). Sterkste cel H4 grote candle 'mee': +0,21% t 1,9 / +0,12% t 1,3 / +0,02% · zilver +0,30% | AFGEVALLEN. INZICHT: hoe korter het tijdframe, hoe zwaarder de kosten — scalpen op goud kost structureel geld |
| 15-12 | Ronde 21 herkenningsmechanismen: 8 grafiekvormen volgens Lo-Mamaysky-Wang (hoofd-schouders, driehoek, rechthoek, verbreding) op H1/H4, naaste-buren-voorspelling (50 meest gelijkende momenten uit het verleden), lichte 'beeldlezer' (neuraal net op plaatje van 20 candles) — 20 hypothesen | ronde21_herkenning | 0 van 20 geslaagd. Beste: H4 omgekeerd hoofd-schouders t 0,3 / 0,6 / 1,4; buren H4 t 1,4 / 1,1 / 0,0; beeldlezer H1 leert ontwikkeling (t 2,7) maar validatie t −0,8, test t −0,1 (overfit) | AFGEVALLEN. INZICHT: ook objectief (algoritmisch) herkende grafiekvormen en 'lijkt op vroeger' voorspellen goud na kosten niet |
| 16-12 | Ronde 22 daghandel (opdracht eigenaar): één positie per handelsdag in de richting van de D1-trend (slot > EMA20 > EMA50), stop 0,7%, meeloopstop vanaf +1R, uit 16:50 NY; instap open 18:05 / Londen 03:00 / NY 09:30 / Londen+Azië-bevestiging / NY+nacht-bevestiging — 5 hypothesen | ronde22_daghandel | 0 van 5 geslaagd (vereiste t 3,71). Beste ontwikkeling: Londen+Azië t 2,79 / val −0,66 / test 0,49; Londen t 1,8 / 0,3 / 0,56; zilver bij alle 5 negatief | AFGEVALLEN als bewezen tactiek. Op besluit eigenaar draait Londen+Azië (keuze op ontwikkeling) toch als DAG-poot op demo (0,01 lot, ONBEWEZEN) en alle 5 in de oefenarena |
| 16-12 | Ronde 23 AI-regelboek als vaste tactiek zonder AI: elke 15 min instappen in de richting met de meeste door de code berekende 'kansen' (sweep, structuurbreuk, top/bodem-reactie, uitputting, 12u-beweging), stop 0,5%, doel 2×, met R3–R7 + afkoelen + richtingsrem — 2 hypothesen | ronde23_regelboek | 0 van 2. H23A (≥1 kans, meer dan de andere kant): ontw −0,048 R (t −3,5, n 10.543) / val −0,098 (t −3,8) / test −0,052 (t −2,2); H23B (≥2, marge 2): −0,053 (t −3,8) / −0,026 / −0,014; zilver beide negatief | AFGEVALLEN. INZICHT: de kansenlijst volgen VERLIEST significant na kosten (±−0,03 R bruto, kosten 0,0175 R); het omgekeerde geeft na kosten ook geen voorsprong. De kansen zijn context, geen instapsignaal |
| 16-12 | Ronde 24 historische situatietoets vóór AI-instappen (opdracht eigenaar): tabel per situatie (richting + soorten kansen) op 2003–2019; F1 'alleen toelaten bij bewijs' (n≥200, gem>0, t≥1), F2 'veto bij duidelijk verlies' (t≤−2); toets op ongezien 2020–2024 | ronde24_situatiefilter | 0 van 2 geslaagd. Zonder filter test −0,056 R (t −1,84, n 2.112). F1: test +0,040 R (t 1,02, n 1.353; ontw +0,065 t 3,27), zilver −0,024 → niet bewezen maar wel beter dan geen filter. F2: test −0,077 R (t −2,5) | Volgens prereg R8 = INFORMATIEF (AI en besluitlog tonen de historische cijfers per situatie; geen blokkade). F1 is de beste kandidaat voor een voorzichtigheidsfilter; inschakelen alleen met akkoord eigenaar |
| 16-12 | Ronde 25 uur-sweep (instapregel eigenaar): high/low van het vorige H1-uur, M15 breekt erdoor en sluit terug → instap tegen de doorbraak; stop achter de sweep (min 0,15%), doel 2R (≈ €50+), meeloopstop vanaf +1R; varianten basis / staartje ≥ 50% / na ≥ 3 H1-candles dezelfde kant op | ronde25_uursweep | 0 van 3, alle drie sterk negatief: basis −0,15 R (t −22,8, n 26.662) / −0,065 / −0,093; staartje −0,17 / −0,05 / −0,09; uitputting −0,11 / −0,07 / −0,13; zilver alle negatief | AFGEVALLEN. INZICHT: terugkeer na een uur-sweep verliest op goud structureel (ook vóór kosten), net als eerdere SMC-sweeps; niet als instapregel gebruiken |
| 15-12 | Effect 'AI minder en langer handelen' (min stop 0,5%, 60 min pauze na verlies; besluit eigenaar) op 6.819 instapvoorstellen zonder voorsprong 2024-25 — informatief | ai_minder_handelen_effect | kosten per trade 0,020 → 0,016 R (−20%), trades −17%; netto R/trade willekeurig −0,021 → −0,011, 'koppig' −0,024 → −0,028 (ruis zonder instapvoorsprong) | INZICHT: minder kosten per trade, geen winstmachine; instapvoorsprong blijft nodig |
| 15-12 | Effect '10 AI-posities × 0,6%' (eigenaar 15:58) vs 1 × 2% en 5 × 2%, zelfde 6.819 voorstellen zonder voorsprong 2024-25 — informatief | ai_meerdere_posities_effect (simulate) | koppig: slechtste dag −6,5% (vs −15,8% bij 5×2%), dagen < −5%: 11 (vs 89), weken tot −15%: 17,4 (vs 2,4); willekeurig: slechtste dag −6,0% (vs −14,1%) | INZICHT: veel kleine posities spreiden het risico veel beter dan enkele grote; winst blijft afhangen van een instapvoorsprong |
| 15-12 | Tactiekfabriek generatie 1 (seed 1512): 12.200 regels, 1.182 door 2003-14, top 10 getoetst | fabriek | 0 kandidaten — top bestond uit 'NY-uur 17-18' = dagpauze-artefact (geen trades in 2020-24) | AFGEVALLEN; pauze NY 16:45-18:15 sindsdien uitgesloten |
| 15-12 | Tactiekfabriek generatie 2 (seed 1513): 12.433 regels, 915 door 2003-14, top 10 getoetst (drempel samen t 3,02) | fabriek | 0 kandidaten. Dichtst bij: M15 LONG na sterke rode candle onderin de 12-candle-range, NY 15–21, 16 candles (4 u): ontw t 6,09 / 2015-19 t 1,91 / 2020-24 t 1,96 / samen t 2,74 (< 3,02); zilver + | VOLGLIJST (bijna): 'avond-terugveer na verkoopdruk'; mag als nieuwe vooraf vastgelegde hypothese op de kluis 2025-26 + live schaduw |

### Ronde 26 — arena-kandidaat speler 51 (16-12-2026) — NIET GESLAAGD
k1<−0,1 → SELL, stop 0,3 %, doel 1×, max 30 min. Historisch dev/val/test −0,03 R per trade (t −18 à −22), gelijk aan altijd SELL; zilver ook negatief. Arena-winst (+3,8 R in 32 trades) kwam uit één dalende dag. Zie research/prereg_ronde26_speler51.md.

### Ronde 20 — goud en de dollar (16-12-2026) — NIET GESLAAGD
H20A (EURUSD beweegt fors, goud nog niet → goud volgt, 15 min): ontwikkeling t 3,03 maar validatie t −1,87 en test t −2,03 na kosten; bruto (zilver) wel positief → het effect is te klein voor de kosten. H20B (dagdivergentie herstelt): te weinig gevallen, geen effect. Data: HistData EURUSD 2003–2024 (NY-tijd gecorrigeerd).

### Ronde 27 — EURUSD-patronen voor meerdere markten (16-12-2026) — NIET GESLAAGD
H27A sweep van het dagextreem (omslag), H27B doorbraak Aziatische range (instapmoment), H27C uitputting RSI H1 (omslag): op EURUSD na kosten in alle drie perioden ≤ 0, op goud ook ≤ 0. Zie research/prereg_ronde27_eurusd_patronen.md.

### Data: zilver opgeschoond (16-12-2026)
ft_XAGUSD_M1 2003–2010 bleek onbruikbaar (mediane 1-min-range 65–234 bp tegen 3–7 bp vanaf 2011; tienduizenden sprongen > 1 %/min). research/zilver_schoon.py: alleen vanaf 2011, spikes > 5 % van de 24-uursmediaan weg (2.189 candles). Zilvercontroles van ronde 20 en 27 gebruikten nog het ruwe bestand; hun oordeel steunde niet op zilver (beide al gezakt op de hoofdmarkt). Voortaan: ft_XAGUSD_M1_schoon.csv.

### Ronde 28 — dollar-scalp "dollar verkoopt → goud koopt" (17-12-2026) — NIET GESLAAGD
H28A 1-min (EURUSD +2σ, goud nog niet mee → 5 min goud): bruto echt (PF 1,17, t 14,5) maar na kosten PF 0,91 t/m 2020 en 0,72 daarna; effect sinds 2015 vrijwel weg. H28B (dollartrend 30 min + goudterugval): geen effect.

### Ronde 29 — methode eigenaar: laatste high/low H1 + supportgebied + trendlijn langs de lows (19-12-2026) — NIET GESLAAGD
3.697 trades 2003–2024: PF 0,91 t/m 2020, 1,00 daarna, −0,09R per trade (ook vóór kosten negatief). Koopkant ≈ 0, verkoopkant duidelijk negatief.

### Ronde 30 — 96 varianten op de trendlijn/support-methode (19-12-2026) — NIET GESLAAGD (beste kandidaat bewaard)
Beste (gekozen op 2003–14): alleen kopen + afwijzingscandle + doel 3R. Ongezien positief (val t 1,17 PF 1,23; test t 0,79 PF 1,14) maar niet significant; PF 2021–24 0,89. Mogelijk grotendeels de lange stijging van goud. Kandidaat 'TL-koop' voor eventuele demo-meting (ONBEWEZEN).

### Ronde 32 — uitbouw methode eigenaar, 48 varianten (19-12-2026) — NIET GESLAAGD, beste kandidaat tot nu toe
'TL-koop v2': H1 trendlijn stijgende bodems + supportgebied, afwijzingscandle, koopstop 0,1×ATR boven die candle (3 candles geldig), stop onder candle/trendlijn −0,1×ATR, doel 3R, max 48 u. 2003–19 t 2,20 PF 1,23; 2020–24 PF 1,10; 2025–26 (ongezien) PF 1,46 (n 83, t 1,26). Zilver negatief. ONBEWEZEN; geschikt als demo-meetpoot.

### Ronde 33 — bovenlijn langs de toppen op TL v2 (19-12-2026) — NIET VERSCHERPT
Hogere toppen (B1): PF 1,28/1,20/1,28 vs basis 1,23/1,10/1,46, met 37% minder trades. Doel op bovenlijn (B2) zwak op 2003–19. Geen wig (B3) geen verbetering.

### Ronde 34 — cobalt (IMF maanddata 1990–2024) (20-12-2026) — ONDERZOEK, niet verhandelbaar bij broker
Trend 3 mnd +12%/jaar, t 1,94 (onder teller-lat 3,85); tegen-de-trend t −2,75. Trendvolgen op maandbasis past het best; geen bewezen voorsprong. Broker heeft geen cobalt.

### Ronde 35/36 — cobalt in yuan en metalen voor 'kantoor 2' (20-12-2026) — NIET GESLAAGD
Yuan ≈ dollar (correlatie 0,99; dollar iets beter). Koper/nikkel/zilver: dagelijks trendvolgen bij de broker na spread+swap nergens PF ≥ 1,30; beste koper Donchian (PF 1,17 t/m 2020, 0,94 erna). Nikkel te korte historie (2023–).

### Ronde 37 — FOMC (20-12-2026)
| H37A pre-FOMC-drift (long 24 u vóór verklaring) | ronde37_fomc | +0,007% t 0,07 / +0,10% t 1,36 / +0,13% t 1,23; zilver t 2,71 | AFGEVALLEN (pas na 2015) |
| H37B na-FOMC-doorloop (richting 13:55→14:45 ET, 24 u) | ronde37_fomc | +0,30% t 1,42 / +0,20% t 1,14 / +0,18% t 0,99 (PF 1,54/1,62/1,48); zilver +0,77% t 3,17 | VOLGLIJST — consistent positief, te weinig n (8/jaar) |
| H37C FOMC-week-opbouw | ronde37_fomc | −0,11% / +0,18% / −0,05% | AFGEVALLEN |

### Ronde 38 — snelle '€5-scalper' op verzoek eigenaar (20-12-2026) — AFGEVALLEN
M5-momentum, terugkeer en trend-terugval; doel 0,5–1×ATR(M5), stop 3×, max 60 min (38) of winst vastzetten en trailen, max 240 min (38b). Alle 9 varianten na kosten PF 0,68–1,03; ±75% winnende trades maar 1 winst ≈ 3,5 verlies. Bruto hooguit PF 1,08 → spread eet de winst op.

### Ronde 39 — kantoor 2: externe EA 'Goud_GroteBar' (StrategyQuant X) nagebouwd (21-12-2026) — KANDIDAAT (demo kantoor 2)
H4 long na grote stijgende bar (body > 1,75×ATR20), stop 2,3×ATR14, doel 1,6×ATR14, uit onder laagste low 30 of na 12 candles. 2003–2026: n 398, t 3,64, PF 1,51; PF t/m 2020 1,57, vanaf 2021 1,36; test 2020–24 zwak (PF 1,07). Boven willekeurig kopen. Route A/B niet gehaald.

### Ronde 40-42 — weektrend, downtrend-herkenning, kantoor 2 doorgetest (23-12-2026)
| Ronde | Hypothese | Uitkomst | Oordeel |
|---|---|---|---|
| 40 | WEEKTREND_V1, 12 varianten (3 instappen, 2 uitstappen, koop/verkoop) | beste koop: UITBRAAK+TREND PF 1,26 t/m 2020 / 2,14 vanaf 2021; verkoop zonder voorsprong | AFGEVALLEN; koopvariant alleen op papier meten (WT, akkoord eigenaar) |
| 41 | Downtrend eerder herkennen: SNEL, STRUCTUUR, VANAF TOP | PF 0,83 / 0,77 / 0,87 | AFGEVALLEN |
| 42 | GroteBar: verkoopspiegel (2), trendfilter (2), H1, D1 | 0 van 6; basis PF 1,61 / 1,40, test 2020-24 PF 1,09, zilver 1,04 | basis blijft KANDIDAAT, EA ongewijzigd |
Details: research/RONDE40_UITSLAG.md en research/RONDE41_42_UITSLAG.md.

### Ronde 43 + fabriek generatie 3 (23-12-2026) — 0 kandidaten
| Datum | Idee (bron) | Script | Uitkomst | Status |
|---|---|---|---|---|
| 23-12 | Tactiekfabriek generatie 3 (seed 1514): 12.777 regels, 759 door 2003-14, top 10 getoetst (drempel samen t 3,14) | fabriek | 0 kandidaten; beste samen t 1,86 (H1 long vrijdag + sterke candle); 8/10 = vrijdag-long-varianten | AFGEVALLEN |
| 23-12 | H43A Azië koopt westerse daling: NY 08→16:55 daalt ≥ 0,75 ATR → long 19→03 NY (fysieke vraag) | ronde43 | t 0,84 / −1,31 / 0,12; PF 1,06 t/m 2020, 1,16 daarna; zilver −0,145% | AFGEVALLEN |
| 23-12 | H43B weekomkeer |z| ≥ 1,5 (Lehmann 1990), ma 02 → vr 16 NY | ronde43 | t −0,02 / −0,92 / 0,81; PF 1,00 / 1,18; n te klein (28 val) | AFGEVALLEN |
| 23-12 | H43C slotlocatie-doorloop: slot in bovenste/onderste 10% bij range ≥ ATR → mee 19→16 NY (Kyle 1985) | ronde43 | t 0,47 / −0,76 / 1,29; PF 1,07 / 1,22; zilver +0,128% t 1,0 | AFGEVALLEN |
Details: research/RONDE43_UITSLAG.md. Info: onvoorwaardelijk long 19→03 NY PF 1,18 / 1,10 / 1,15 (= G2-beeld, onder PF 1,30).

