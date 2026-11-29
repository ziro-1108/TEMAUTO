@echo off
setlocal
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
set "TEM_PYTHON=python"
if exist "..\work\tem-cv-env\Scripts\python.exe" set "TEM_PYTHON=%~dp0..\work\tem-cv-env\Scripts\python.exe"
if exist "backend\.venv\Scripts\python.exe" set "TEM_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
echo Local preview: http://127.0.0.1:8877/?preview=1
echo Preview uses a separate SQLite database. Production remains MySQL.
"%TEM_PYTHON%" preview.py
if errorlevel 1 pause
