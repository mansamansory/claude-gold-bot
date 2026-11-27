@echo off
REM Eenmalig: laat de bot automatisch starten wanneer jij inlogt (via de Windows-map Opstarten, geen beheerdersrechten nodig).
set "SU=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
(echo @echo off& echo start "" "%~dp0AUTOSTART.bat") > "%SU%\ClaudeGoldBot.bat"
if exist "%SU%\ClaudeGoldBot.bat" (echo Klaar: de bot start voortaan automatisch ongeveer 45 seconden na het inloggen.) else (echo Aanmaken mislukt.)
echo Verwijderen kan met AUTOSTART_REMOVE.bat
pause
