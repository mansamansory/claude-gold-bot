@echo off
REM Gratis minuutdata goud en zilver (Dukascopy, sinds 2004). Geen account, raakt de bot niet aan.
REM Duurt lang (uren). Mag onderbroken worden: opnieuw starten gaat verder waar het was.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\export_dukascopy.py XAUUSD XAGUSD --van 2004
pause
