@echo off
REM Launch the Smart Student Performance System (opens in your web browser).
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The application has not been set up yet - running setup first...
  call setup.bat
)
echo Starting the application... (close this window or press Ctrl+C to stop it)
".venv\Scripts\python.exe" -m streamlit run app\Home.py
endlocal
