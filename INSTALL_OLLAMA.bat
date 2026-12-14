@echo off
REM Installeert Ollama (gratis lokale AI, MIT-licentie) via winget, stil. Gestart door de waakhond (data\OLLAMA_INSTALL).
cd /d "%~dp0"
if not exist logs mkdir logs
set "LOG=logs\ollama_install.log"
echo [%date% %time%] start > "%LOG%"
set "OEXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if exist "%OEXE%" (echo al geinstalleerd >> "%LOG%"& goto starten)
where winget >> "%LOG%" 2>&1
if errorlevel 1 (echo FOUT: winget ontbreekt op deze pc> data\OLLAMA_KLAAR& goto einde)
winget install --id Ollama.Ollama -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity >> "%LOG%" 2>&1
:starten
if not exist "%OEXE%" (echo FOUT: ollama.exe niet gevonden na installatie> data\OLLAMA_KLAAR& goto einde)
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
echo OK> data\OLLAMA_KLAAR
:einde
echo [%date% %time%] klaar >> "%LOG%"
