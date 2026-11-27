@echo off
REM Exporteert M1-historie van andere markten (alleen lezen) voor patroononderzoek. Geen orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
for %%S in (XAGUSD EURUSD USDJPY US500) do python tools\export_history.py 24 %%S
pause
