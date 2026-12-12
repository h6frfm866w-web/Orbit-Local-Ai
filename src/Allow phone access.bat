@echo off
title Allow phone access to Nyvorra
cd /d "%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo.
  echo   Windows will ask for permission to change the firewall. Click Yes.
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo.
echo   Letting Nyvorra through the Windows firewall on private networks...
netsh advfirewall firewall delete rule name=all program="%~dp0app\venv\Scripts\python.exe" >nul 2>&1
netsh advfirewall firewall delete rule name="Orbit" >nul 2>&1
netsh advfirewall firewall delete rule name="Orbit (port)" >nul 2>&1
netsh advfirewall firewall add rule name="Orbit" dir=in action=allow program="%~dp0app\venv\Scripts\python.exe" enable=yes profile=private >nul
netsh advfirewall firewall add rule name="Orbit (port)" dir=in action=allow protocol=TCP localport=7860-7879 enable=yes profile=private >nul
echo   Done.
echo.
echo   Your phone can only reach Nyvorra when this PC's Wi-Fi is set to a Private network.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$p = Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -eq 'Public' };" ^
  "if (-not $p) { Write-Host '  Your network is already Private. All set.' -ForegroundColor Green; exit };" ^
  "foreach ($n in $p) { Write-Host ('  ' + $n.Name + ' is set to Public.') -ForegroundColor Yellow };" ^
  "$a = Read-Host '  Set it to Private now? Only do this on your home Wi-Fi (y/n)';" ^
  "if ($a -match '^[yY]') { $p | Set-NetConnectionProfile -NetworkCategory Private; Write-Host '  Set to Private.' -ForegroundColor Green }"
echo.
echo   Now open Nyvorra, press "Use on your phone" and scan the code.
echo.
pause
