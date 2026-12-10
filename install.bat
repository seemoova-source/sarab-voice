@echo off
chcp 65001 >nul
setlocal
title Sarab setup
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind nopy
  exit /b 1
)

echo [1/4] Creating environment...
python -m venv .venv >nul 2>&1
if errorlevel 1 goto :err

echo [2/4] Updating pip...
call .venv\Scripts\python.exe -m pip install --upgrade pip -q --disable-pip-version-check >nul 2>&1

echo [3/4] Installing torch (CPU)...
call .venv\Scripts\python.exe -m pip install -q --disable-pip-version-check "torch==2.5.1" "torchaudio==2.5.1" --index-url https://download.pytorch.org/whl/cpu >nul 2>&1
if errorlevel 1 goto :err

echo [4/4] Installing speech libraries...
call .venv\Scripts\python.exe -m pip install -q --disable-pip-version-check --prefer-binary --ignore-requires-python coqui-tts soundfile numpy >nul 2>&1
call .venv\Scripts\python.exe -m pip install -q --disable-pip-version-check --prefer-binary "transformers>=4.57,<5" "huggingface_hub<1.0" >nul 2>&1

echo Checking installation...
call .venv\Scripts\python.exe -c "import torch, TTS; from TTS.tts.models.xtts import Xtts; print('OK')" >nul 2>&1
if errorlevel 1 goto :err

echo Done.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind done
exit /b 0

:err
echo Setup failed.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind error -detail "step 4/4"
exit /b 1
