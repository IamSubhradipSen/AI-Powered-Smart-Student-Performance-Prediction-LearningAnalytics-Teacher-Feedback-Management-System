@echo off
REM ==========================================================================
REM  Smart Student Performance System - one-time setup for Windows
REM  Double-click this file (or run it in PowerShell / Command Prompt).
REM ==========================================================================
setlocal
cd /d "%~dp0"
echo.
echo === Smart Student Performance System - setup ===
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo ERROR: Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
  echo        and tick "Add python.exe to PATH" during installation, then run this file again.
  pause
  exit /b 1
)

REM If an earlier run was interrupted the virtual environment may be damaged - detect and rebuild it.
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pip --version >nul 2>nul
  if errorlevel 1 (
    echo The existing virtual environment is damaged - rebuilding it...
    rmdir /s /q ".venv"
  )
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo ERROR: could not create the virtual environment.
    pause
    exit /b 1
  )
)

echo Installing dependencies - the first time takes a few minutes. Please do not close this window.
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Some packages failed to install - retrying without SHAP. A built-in fallback will explain predictions.
  ".venv\Scripts\python.exe" -m pip install -r requirements-core.txt
  if errorlevel 1 (
    echo ERROR: dependency installation failed. Check your internet connection and run setup again.
    pause
    exit /b 1
  )
)

echo.
echo Running project setup - database upgrade, model training, self-test...
".venv\Scripts\python.exe" setup_project.py
if errorlevel 1 (
  echo.
  echo Setup did not finish. Please read the message above.
  pause
  exit /b 1
)

echo.
echo ==========================================================
echo  All done!  Start the application with:  run.bat
echo ==========================================================
pause
endlocal
