@echo off
REM Koppelt Telegram: vindt je chat-ID en stuurt een testbericht.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
REM Houdt pakketten automatisch bij (na updates van de bot)
python -m pip install -q --disable-pip-version-check -r requirements.txt
python tools\telegram_setup.py
pause
