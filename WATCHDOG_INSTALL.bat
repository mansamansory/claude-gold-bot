@echo off
REM Eenmalig: maak een Windows-taak die elke 15 minuten de waakhond draait (geen beheerdersrechten nodig).
schtasks /Create /F /SC MINUTE /MO 15 /TN "ClaudeGoldBot Waakhond" /TR "\"%~dp0.venv\Scripts\pythonw.exe\" \"%~dp0tools\watchdog.py\""
if %errorlevel%==0 (echo Klaar: de waakhond controleert de bot nu elk kwartier. Logboek: logs\watchdog.log) else (echo Aanmaken mislukt.)
echo Verwijderen kan met WATCHDOG_REMOVE.bat
pause
