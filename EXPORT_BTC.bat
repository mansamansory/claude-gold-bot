@echo off
REM Openbare BTC-EUR-koersdata van Bitvavo (geen account, geen orders). Duurt een paar minuten.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\export_crypto.py BTC-EUR 1d 4h 1h
pause
