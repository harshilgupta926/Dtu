@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
set "FOUNDERLINK_API=http://127.0.0.1:8000"
start "FounderLink API" /D "%CD%" ".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
start "FounderLink UI" /D "%CD%" ".venv\Scripts\python.exe" -m streamlit run frontend/app.py --server.port 8501 --server.address 127.0.0.1
exit /b 0
:fail
echo Setup failed. Check Python 3.12, internet and disk space.
pause
exit /b 1
