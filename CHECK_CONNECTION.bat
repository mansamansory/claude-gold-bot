@echo off
REM Fase 2: test MT5 + tijdstempels + Telegram. Plaatst GEEN orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
REM Houdt pakketten automatisch bij (na updates van de bot)
python -m pip install -q --disable-pip-version-check -r requirements.txt
python tools\check_connection.py
pause
