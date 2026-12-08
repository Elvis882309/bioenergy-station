@echo off
setlocal
set "SRC=%~dp0app"
set "DEST=%LOCALAPPDATA%\Programs\BioenergyStation"
if not exist "%SRC%\BioenergyStation.exe" (
  echo [ERROR] Installer payload is missing: %SRC%
  pause
  exit /b 1
)
echo Installing Bioenergy Station to "%DEST%" ...
if not exist "%DEST%" mkdir "%DEST%"
robocopy "%SRC%" "%DEST%" /E /NFL /NDL /NJH /NJS /NP /R:2 /W:1 >nul
copy /Y "%~dp0uninstall.cmd" "%DEST%\uninstall.cmd" >nul
copy /Y "%~dp0uninstall.ps1" "%DEST%\uninstall.ps1" >nul
copy /Y "%~dp0README-offline.txt" "%DEST%\README-offline.txt" >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-shortcuts.ps1" -Dest "%DEST%"
if errorlevel 1 (
  echo [WARN] Shortcut creation failed; you can still run "%DEST%\BioenergyStation.exe".
)
start "" "%DEST%\BioenergyStation.exe"
exit /b 0
