@echo off
REM Installeert Tailscale (gratis prive-netwerk tussen eigen apparaten) via winget. Gestart door de waakhond
REM (data\TAILSCALE_INSTALL, akkoord eigenaar 14-12-2026 20:49). Inloggen doet de eigenaar zelf.
cd /d "%~dp0"
if not exist logs mkdir logs
set "LOG=logs\tailscale_install.log"
echo [%date% %time%] start > "%LOG%"
set "TEXE=%ProgramFiles%\Tailscale\tailscale-ipn.exe"
if exist "%TEXE%" (echo al geinstalleerd >> "%LOG%"& goto starten)
where winget >> "%LOG%" 2>&1
if errorlevel 1 (echo FOUT: winget ontbreekt op deze pc> data\TAILSCALE_KLAAR& goto einde)
winget install --id Tailscale.Tailscale -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity >> "%LOG%" 2>&1
:starten
if not exist "%TEXE%" (echo FOUT: Tailscale niet gevonden na installatie - mogelijk is de Windows-toestemmingsvraag geweigerd of niet beantwoord> data\TAILSCALE_KLAAR& goto einde)
start "" "%TEXE%"
echo OK> data\TAILSCALE_KLAAR
:einde
echo [%date% %time%] klaar >> "%LOG%"
