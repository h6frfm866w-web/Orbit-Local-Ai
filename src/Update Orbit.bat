@echo off
title Update Orbit
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
echo.
echo   Orbit updater
echo   =============
echo.
if not exist "app\venv\Scripts\python.exe" (
  echo   Orbit is not installed in this folder yet. Double-click "Install Orbit.bat" first.
  echo.
  pause
  exit /b 1
)
if not exist "app\updater.py" (
  echo   This Orbit is too old for this updater.
  echo.
  pause
  exit /b 1
)
"app\venv\Scripts\python.exe" "installer\update_orbit.py" %*
echo.
pause
