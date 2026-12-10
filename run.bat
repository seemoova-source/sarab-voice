@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind error -detail "run.bat - install first"
  exit /b 1
)
start "" .venv\Scripts\pythonw.exe sarab_gui.py
exit /b 0
