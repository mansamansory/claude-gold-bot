@echo off
REM Live dashboard (alleen lezen): candles + signalen + posities in je browser op http://127.0.0.1:8765
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\dashboard.py
pause
