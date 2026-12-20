@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel% equ 0 (set PY=py) else (set PY=python)
echo === 1. ping RCC ===
%PY% rcc.py ping
echo.
echo === 2. render test avatar (renders\test.png) ===
%PY% rcc.py test
echo.
pause
