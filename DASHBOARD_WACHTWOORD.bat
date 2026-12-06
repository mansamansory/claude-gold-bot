@echo off
REM Stel het wachtwoord voor het dashboard in (nodig voor gebruik vanaf je telefoon).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python tools\dashboard_auth.py
pause
