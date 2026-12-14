@echo off
REM Bouwt "Claude Gold Bot.exe" (Windows-app: venster met dashboard, icoon naast de klok, meldingen) uit tools\app.py.
REM De .exe start alleen de bot en het dashboard; updates van de bot hebben geen nieuwe .exe nodig.
cd /d "%~dp0"
if not exist logs mkdir logs
set "LOG=logs\build_exe.log"
echo [%date% %time%] start > "%LOG%"
tasklist /FI "IMAGENAME eq Claude Gold Bot.exe" | find /I "Claude Gold Bot.exe" >nul
if not errorlevel 1 (echo FOUT: de app is open - sluit hem via het icoon naast de klok, App afsluiten, en probeer opnieuw> data\BUILD_KLAAR& goto einde)
call .venv\Scripts\activate.bat >> "%LOG%" 2>&1
python -m pip install -q --disable-pip-version-check pyinstaller pywebview pystray pillow >> "%LOG%" 2>&1
if errorlevel 1 (echo FOUT: pakketten installeren mislukt> data\BUILD_KLAAR& goto einde)
python -m PyInstaller --noconfirm --onefile --windowed --name "Claude Gold Bot" --icon "%~dp0tools\cgb.ico" --paths "%~dp0tools" --hidden-import launcher --hidden-import setup_core --hidden-import setup_wizard --distpath "%~dp0build\dist" --workpath "%~dp0build\pyi" --specpath "%~dp0build" "%~dp0tools\app.py" >> "%LOG%" 2>&1
if not exist "%~dp0build\dist\Claude Gold Bot.exe" (echo FOUT: PyInstaller leverde geen .exe op> data\BUILD_KLAAR& goto einde)
move /Y "%~dp0build\dist\Claude Gold Bot.exe" "%~dp0Claude Gold Bot.exe" >> "%LOG%" 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Claude Gold Bot.lnk'); $s.TargetPath='%~dp0Claude Gold Bot.exe'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0tools\cgb.ico'; $s.Save()" >> "%LOG%" 2>&1
echo OK> data\BUILD_KLAAR
:einde
if exist data\BUILD_BEZIG del data\BUILD_BEZIG
echo [%date% %time%] klaar >> "%LOG%"
if /i not "%~1"=="auto" (type data\BUILD_KLAAR& pause)
