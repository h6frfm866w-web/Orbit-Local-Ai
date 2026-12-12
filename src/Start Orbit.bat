@echo off
title Nyvorra
cd /d "%~dp0"
chcp 65001 >nul
if not exist "app\venv\Scripts\python.exe" (
  echo.
  echo   Nyvorra is not installed yet. Double-click "Install Nyvorra.bat" first.
  echo.
  pause
  exit /b 1
)
set PYTHONUTF8=1
"app\venv\Scripts\python.exe" "app\server.py" --open
if errorlevel 1 (
  echo.
  echo   Nyvorra stopped because of an error. The lines above say what went wrong.
  echo   If you moved the Nyvorra folder, run "Install Nyvorra.bat" again to fix it.
  echo.
  pause
)
