@echo off
REM Stel het wachtwoord voor het dashboard in (nodig voor gebruik vanaf je telefoon). Opent een venster.
cd /d "%~dp0"
set "PYW=.venv\Scripts\pythonw.exe"
if not exist "%PYW%" set "PYW=python\pythonw.exe"
start "" "%PYW%" tools\dashboard_auth.py
