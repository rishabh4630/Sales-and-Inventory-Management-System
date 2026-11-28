@echo off
REM Sales and Inventory Management System - Windows launcher
REM Double-click this file, or run it from Command Prompt.
cd /d %~dp0
where py >nul 2>nul
if %errorlevel%==0 (
  py -m pip install -r requirements.txt
  py app.py
) else (
  python -m pip install -r requirements.txt
  python app.py
)
pause
