@echo off
title Update Nyvorra
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
echo.
echo   Nyvorra updater
echo   =============
echo.
if not exist "app\venv\Scripts\python.exe" (
  echo   Nyvorra is not installed in this folder yet. Double-click "Install Nyvorra.bat" first.
  echo.
  pause
  exit /b 1
)
if not exist "app\updater.py" (
  echo   This Nyvorra is too old for this updater.
  echo.
  pause
  exit /b 1
)
"app\venv\Scripts\python.exe" "installer\update_orbit.py" %*
echo.
pause
