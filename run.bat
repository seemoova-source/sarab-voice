@echo off
chcp 65001 >nul
title سَراب
if not exist .venv\Scripts\python.exe (
  echo شغّل install.bat الأول.
  pause
  exit /b 1
)
call .venv\Scripts\python.exe sarab_gui.py
if errorlevel 1 pause
