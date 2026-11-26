@echo off
REM Start de bot in de modus uit config\settings.json. Geen automatische herstartlus.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python main.py
echo Bot gestopt (exitcode %errorlevel%). Zie logs\bot.log
pause
