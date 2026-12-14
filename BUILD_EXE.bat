@echo off
REM Bouwt "Claude Gold Bot.exe" (starter met statusvenster) uit tools\launcher.py. Eenmalig nodig:
REM de .exe start alleen de bot en het dashboard; updates van de bot hebben geen nieuwe .exe nodig.
cd /d "%~dp0"
if not exist logs mkdir logs
set "LOG=logs\build_exe.log"
echo [%date% %time%] start > "%LOG%"
call .venv\Scripts\activate.bat >> "%LOG%" 2>&1
python -m pip install -q --disable-pip-version-check pyinstaller >> "%LOG%" 2>&1
if errorlevel 1 (echo FOUT: pyinstaller installeren mislukt> data\BUILD_KLAAR& goto einde)
python -m PyInstaller --noconfirm --onefile --windowed --name "Claude Gold Bot" --icon "%~dp0tools\cgb.ico" --distpath "%~dp0." --workpath "%~dp0build\pyi" --specpath "%~dp0build" "%~dp0tools\launcher.py" >> "%LOG%" 2>&1
if not exist "%~dp0Claude Gold Bot.exe" (echo FOUT: PyInstaller leverde geen .exe op> data\BUILD_KLAAR& goto einde)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Claude Gold Bot.lnk'); $s.TargetPath='%~dp0Claude Gold Bot.exe'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0tools\cgb.ico'; $s.Save()" >> "%LOG%" 2>&1
echo OK> data\BUILD_KLAAR
:einde
echo [%date% %time%] klaar >> "%LOG%"
if /i not "%~1"=="auto" (type data\BUILD_KLAAR& pause)
