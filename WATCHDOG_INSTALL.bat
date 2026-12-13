@echo off
REM Eenmalig: maak een Windows-taak die elke minuut de waakhond draait (geen beheerdersrechten nodig).
schtasks /Create /F /SC MINUTE /MO 1 /TN "ClaudeGoldBot Waakhond" /TR "\"%~dp0.venv\Scripts\pythonw.exe\" \"%~dp0tools\watchdog.py\""
if %errorlevel%==0 (echo Klaar: de waakhond controleert de bot nu elke minuut en luistert naar /botaan in Telegram als de bot uit staat. Logboek: logs\watchdog.log) else (echo Aanmaken mislukt.)
echo Verwijderen kan met WATCHDOG_REMOVE.bat
pause
