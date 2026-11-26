@echo off
REM Vraagt de bot netjes te stoppen (binnen enkele seconden). Open posities houden hun broker-side SL/TP.
cd /d "%~dp0"
type nul > data\STOP
echo Stopverzoek geplaatst.
timeout /t 3 >nul
