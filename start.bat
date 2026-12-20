@echo off
rem Double-click to start Panchnama on Windows. The first run installs what it needs.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Setting up, this happens once...
  python -m venv .venv || goto :failed
)
.venv\Scripts\python.exe -c "import fastapi, uvicorn, sklearn, httpx, multipart" 2>nul || .venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto :failed
if not exist .env copy .env.example .env >nul
start "" http://localhost:8000
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000 --env-file .env
pause
exit /b
:failed
echo Setup did not finish. Install Python 3.11 or newer from python.org, then try again.
pause
exit /b 1
