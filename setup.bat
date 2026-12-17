@echo off
cd /d "%~dp0"
where git >nul 2>&1 || (echo Install Git for Windows and run setup again. & exit /b 1)
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>&1
  if errorlevel 1 (python -m venv .venv) else (py -3 -m venv .venv)
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
if not exist ".env" copy ".env.example" ".env" >nul
echo Setup complete. Run start.bat. For live mode, edit .env locally first.
