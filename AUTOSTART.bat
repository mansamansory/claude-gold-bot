@echo off
REM Wordt door Windows Taakplanner gestart bij inloggen. Wacht op netwerk en start dan de bot.
cd /d "%~dp0"
timeout /t 45 /nobreak >nul
start "Claude Gold Bot" "%~dp0START_BOT.bat"
