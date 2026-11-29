@echo off
REM Zoekt bitcoin/crypto-symbolen bij de broker. Alleen lezen, geen orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\find_symbols.py BTC ETH CRYPTO
pause
