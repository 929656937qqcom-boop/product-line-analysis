@echo off
setlocal

set "PROJECT_ROOT=%~dp0"
echo [INFO] Project: %PROJECT_ROOT%

powershell -NoProfile -ExecutionPolicy Bypass -File "%PROJECT_ROOT%deploy\deploy_color_gel_report.ps1"
set "CODE=%ERRORLEVEL%"

if not "%CODE%"=="0" (
  echo [ERROR] Deploy failed. Exit code: %CODE%
  pause
  exit /b %CODE%
)

echo [OK] Deploy completed.
pause
exit /b 0
