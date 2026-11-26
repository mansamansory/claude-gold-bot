@echo off
REM Fase 2: test MT5 + tijdstempels + Telegram. Plaatst GEEN orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\check_connection.py
pause
