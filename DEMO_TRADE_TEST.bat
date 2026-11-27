@echo off
REM Fase 5: een gecontroleerde DEMO-testtrade (0,01 lot, SL en TP). Stop eerst de bot met STOP_BOT.bat.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m pip install -q --disable-pip-version-check -r requirements.txt
python tools\demo_trade_test.py
pause
