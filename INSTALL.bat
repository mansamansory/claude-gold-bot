@echo off
REM CLAUDE GOLD BOT - eenmalige installatie op Windows
cd /d "%~dp0"
where python >nul 2>nul || (echo Python niet gevonden. Installeer Python 3.11+ van python.org en vink "Add to PATH" aan. & pause & exit /b 1)
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if not exist config\secrets.env copy config\secrets.example.env config\secrets.env
echo.
echo Installatie klaar. Vul nu je demo-gegevens en Telegram-token in (Kladblok opent).
notepad config\secrets.env
echo Volgende stap: CHECK_CONNECTION.bat
pause
