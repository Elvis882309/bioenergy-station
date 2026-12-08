@echo off
setlocal
set "DEST=%~dp0"
for %%I in ("%DEST%.") do set "TARGET=%%~fI"
taskkill /IM BioenergyStation.exe /F >nul 2>&1
timeout /t 2 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%DEST%uninstall.ps1" -Dest "%DEST%"
> "%TEMP%\bioenergy_cleanup.cmd" (
  echo @echo off
  echo ping 127.0.0.1 -n 3 ^>nul
  echo rmdir /s /q "%TARGET%"
  echo del /f /q "%%~f0"
)
start "" /b cmd /c "%TEMP%\bioenergy_cleanup.cmd"
exit /b 0
