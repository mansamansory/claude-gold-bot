@echo off
REM Route 2: lange historie op dag- en 4-uursbasis voor swing-onderzoek. Alleen lezen, geen orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\export_tf.py D1 20 XAUUSD
python tools\export_tf.py H4 20 XAUUSD
python tools\export_tf.py D1 20 XAGUSD
pause
