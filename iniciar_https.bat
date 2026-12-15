@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" deploy\serve_https.py
) else (
  py -3 deploy\serve_https.py
)
pause
