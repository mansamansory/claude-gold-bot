@echo off
REM Onderzoek: H4- en D1-historie van andere metalen (zilver, platina). Alleen lezen, geen orders.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\export_tf.py H4 20 XAGUSD
python tools\export_tf.py H4 20 XPTUSD
python tools\export_tf.py D1 20 XPTUSD
pause
