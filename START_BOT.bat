@echo off
REM Start de bot in de modus uit config\settings.json. Geen automatische herstartlus.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
REM Houdt pakketten automatisch bij (na updates van de bot)
python -m pip install -q --disable-pip-version-check -r requirements.txt
python main.py
echo Bot gestopt (exitcode %errorlevel%). Zie logs\bot.log
pause
