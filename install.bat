@echo off
chcp 65001 >nul
title تثبيت سَراب
echo ============================================
echo   سَراب - تثبيت البرنامج (مرة واحدة بس)
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo مفيش بايثون على الجهاز.
  echo نزّل Python 3.11 من python.org وعلّم على Add to PATH وقت التثبيت، وبعدين شغّل الملف ده تاني.
  pause
  exit /b 1
)

echo [1/4] بنعمل بيئة خاصة بالبرنامج...
python -m venv .venv
if errorlevel 1 goto :err

echo [2/4] بنحدّث pip...
call .venv\Scripts\python.exe -m pip install --upgrade pip -q

echo [3/4] بننزّل torch (نسخة المعالج، حوالي 200 ميجا)...
call .venv\Scripts\python.exe -m pip install -q torch --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto :err

echo [4/4] بننزّل باقي المكتبات (coqui-tts وغيره)...
call .venv\Scripts\python.exe -m pip install -q --ignore-requires-python coqui-tts soundfile huggingface_hub
call .venv\Scripts\python.exe -m pip install -q "transformers>=4.57,<5"
call .venv\Scripts\python.exe -m pip install -q mishkal

echo.
echo خلص التثبيت. شغّل run.bat
pause
exit /b 0

:err
echo.
echo حصل خطأ في التثبيت. صوّر الشاشة دي وابعتلي الصورة.
pause
exit /b 1
