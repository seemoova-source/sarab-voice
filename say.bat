@echo off
chcp 65001 >nul
rem استخدام من سطر الأوامر:
rem   say.bat "النص" "مسار عيّنة صوتك"
if not exist .venv\Scripts\python.exe (
  echo شغّل install.bat الأول.
  exit /b 1
)
call .venv\Scripts\python.exe sarab_voice.py --text %1 --ref %2 --out out.wav
pause
