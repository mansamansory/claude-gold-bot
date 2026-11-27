@echo off
REM Onderzoek: spread per minuut (kosten in het Aziatische blok). Alleen lezen, geen orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\export_spread.py 180 XAUUSD
pause
