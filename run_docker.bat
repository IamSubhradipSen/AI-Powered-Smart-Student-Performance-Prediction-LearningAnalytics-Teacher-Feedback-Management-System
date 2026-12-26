@echo off
REM Start the project in Docker (Docker Desktop must be running). First start takes a few minutes.
cd /d "%~dp0"
echo Starting with Docker... open http://localhost:8501 when you see "You can now view your Streamlit app".
docker compose up --build
pause
