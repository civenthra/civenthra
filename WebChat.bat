@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Set up .venv first. See README.md or README.zh-CN.md.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m civenthra.webchat
if errorlevel 1 pause
