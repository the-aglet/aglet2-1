@echo off
cd /d "%~dp0"
set PORT=80
echo Starting Aglet on port 80 - open http://aglets.com/
where py >nul 2>nul
if %errorlevel% equ 0 (
    py server.py
) else (
    python server.py
)
pause
