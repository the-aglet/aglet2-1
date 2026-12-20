@echo off
cd /d "%~dp0"
rem RCC only trusts aglets.com hosts, so it must reach this site through that name (port 80 -> 8000 portproxy)
set AGLET_SITE_URL=http://www.aglets.com
where py >nul 2>nul
if %errorlevel% equ 0 (
    py server.py
) else (
    python server.py
)
pause
