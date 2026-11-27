@echo off
REM Eenmalig: laat de bot automatisch starten wanneer jij inlogt (Windows Taakplanner).
cd /d "%~dp0"
schtasks /Create /TN "ClaudeGoldBot" /TR "\"%~dp0AUTOSTART.bat\"" /SC ONLOGON /RL LIMITED /F
if errorlevel 1 (echo Aanmaken mislukt. & pause & exit /b 1)
echo.
echo Klaar: de bot start voortaan automatisch ongeveer 45 seconden na het inloggen.
echo Verwijderen kan met AUTOSTART_REMOVE.bat
pause
