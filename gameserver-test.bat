@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel% equ 0 (set PY=py) else (set PY=python)
echo === 1. start the game RCC and check SOAP ===
%PY% gameservers.py check
echo.
echo === 2. servers in the database ===
%PY% gameservers.py list
echo.
echo To boot a real server for place 1:  %PY% gameservers.py run 1
pause
