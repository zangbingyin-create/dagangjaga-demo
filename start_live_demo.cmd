@echo off
chcp 65001 >nul
cd /d "%~dp0"
python start_live_demo.py
if errorlevel 1 (
  echo.
  echo Live demo failed. See the message above.
  pause
)
