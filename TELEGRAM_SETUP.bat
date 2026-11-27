@echo off
REM Koppelt Telegram: vindt je chat-ID en stuurt een testbericht.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\telegram_setup.py
pause
