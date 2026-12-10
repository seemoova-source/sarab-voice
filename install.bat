@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
title Sarab setup
cd /d "%~dp0"
set "LOG=%~dp0install-log.txt"
set "STEP=start"
echo ==== Sarab setup %DATE% %TIME% ==== > "%LOG%"

where python >nul 2>nul
if errorlevel 1 (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind nopy
  exit /b 1
)

python --version >> "%LOG%" 2>&1
for /f "delims=" %%v in ('python -c "import sys;print(sys.executable)"') do set "PYEXE=%%v"
echo python path: !PYEXE! >> "%LOG%"
for /f "delims=" %%v in ('python -c "import sys;print(sys.version_info[1])"') do set "PYMIN=%%v"
for /f "delims=" %%v in ('python -c "import sys;print(sys.version_info[0])"') do set "PYMAJ=%%v"
echo python major.minor: !PYMAJ!.!PYMIN! >> "%LOG%"

set "TORCHVER="
if "!PYMAJ!"=="3" (
  if !PYMIN! GEQ 10 if !PYMIN! LEQ 12 set "TORCHVER=2.5.1"
  if !PYMIN! GEQ 13 if !PYMIN! LEQ 13 set "TORCHVER=2.7.1"
)
if not defined TORCHVER (
  echo unsupported python: !PYMAJ!.!PYMIN! >> "%LOG%"
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind badpy -detail "!PYMAJ!.!PYMIN!"
  exit /b 1
)
echo torch version chosen: !TORCHVER! >> "%LOG%"

set "STEP=0/4 cleaning old environment"
echo [0/4] Cleaning old environment...
if exist ".venv" (
  echo removing old .venv folder >> "%LOG%"
  rmdir /s /q ".venv" >> "%LOG%" 2>&1
  if exist ".venv" (
    echo could not delete .venv >> "%LOG%"
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind venvbusy
    exit /b 1
  )
  echo old .venv removed >> "%LOG%"
)

set "STEP=1/4 creating environment"
echo [1/4] Creating environment...
python -m venv .venv >> "%LOG%" 2>&1
if errorlevel 1 goto :err
if not exist ".venv\Scripts\python.exe" goto :err

set "STEP=2/4 updating pip"
echo [2/4] Updating pip...
call .venv\Scripts\python.exe -m pip install --upgrade pip --disable-pip-version-check >> "%LOG%" 2>&1
if errorlevel 1 goto :err

set "STEP=3/4 installing torch %TORCHVER%"
echo [3/4] Installing torch (CPU)...
call .venv\Scripts\python.exe -m pip install --disable-pip-version-check "torch==!TORCHVER!" "torchaudio==!TORCHVER!" --force-reinstall --index-url https://download.pytorch.org/whl/cpu >> "%LOG%" 2>&1
if errorlevel 1 goto :err

set "STEP=4/4 installing speech libraries"
echo [4/4] Installing speech libraries...
call .venv\Scripts\python.exe -m pip install --disable-pip-version-check --prefer-binary --ignore-requires-python coqui-tts soundfile numpy >> "%LOG%" 2>&1
call .venv\Scripts\python.exe -m pip install --disable-pip-version-check --prefer-binary "transformers>=4.57,<5" "huggingface_hub<1.0" six >> "%LOG%" 2>&1

set "STEP=checking installation"
echo Checking installation...
call .venv\Scripts\python.exe -c "import torch, TTS; from TTS.tts.models.xtts import Xtts; print('IMPORT OK')" >> "%LOG%" 2>&1
if errorlevel 1 goto :err

echo OK >> "%LOG%"
echo Done.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind done
exit /b 0

:err
echo.
echo ---- last 40 lines of install-log.txt ----
powershell -NoProfile -Command "Get-Content -Tail 40 '%~dp0install-log.txt'"
echo -----------------------------------------
echo Setup failed at: %STEP%
echo The full log is in install-log.txt next to this file.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0msg.ps1" -kind error -detail "%STEP%"
exit /b 1
