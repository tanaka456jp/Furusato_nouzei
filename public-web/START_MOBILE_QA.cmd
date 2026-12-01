@echo off
setlocal
cd /d "%~dp0"
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js 22 or later is required.
  pause
  exit /b 1
)
node scripts\start-mobile-qa.cjs
set "QA_EXIT=%ERRORLEVEL%"
if not "%QA_EXIT%"=="0" pause
exit /b %QA_EXIT%
