@echo off
REM Fase 4: exporteert echte XAUUSD M1-historie (UTC) voor de backtest. Plaatst GEEN orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m pip install -q --disable-pip-version-check -r requirements.txt
python tools\export_history.py 12
pause
