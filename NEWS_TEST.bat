@echo off
REM Test de nieuwsfeed (kalender + koppen) en stuurt een briefing naar Telegram. Geen orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\news_test.py
pause
