@echo off
title Orbit
cd /d "%~dp0"
chcp 65001 >nul
if not exist "app\venv\Scripts\python.exe" (
  echo.
  echo   Orbit is not installed yet. Double-click "Install Orbit.bat" first.
  echo.
  pause
  exit /b 1
)
set PYTHONUTF8=1
"app\venv\Scripts\python.exe" "app\server.py" --open
if errorlevel 1 (
  echo.
  echo   Orbit stopped because of an error. The lines above say what went wrong.
  echo   If you moved the Orbit folder, run "Install Orbit.bat" again to fix it.
  echo.
  pause
)
