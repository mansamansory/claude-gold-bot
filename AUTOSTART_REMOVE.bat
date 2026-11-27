@echo off
REM Verwijdert de automatische start.
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ClaudeGoldBot.bat" 2>nul
echo Automatische start verwijderd.
pause
