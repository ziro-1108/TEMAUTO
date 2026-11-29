@echo off
setlocal
cd /d "%~dp0"
if not exist .env copy .env.example .env >nul
docker compose up --build -d
if errorlevel 1 (
  echo Docker Desktop must be running. Check the error above.
  pause
  exit /b 1
)
echo App: http://127.0.0.1:8000
echo The first startup may take time while dependencies and MySQL initialize.
echo Logs: docker compose logs -f api worker
pause
