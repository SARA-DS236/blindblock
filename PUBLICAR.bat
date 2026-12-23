@echo off
rem Asistente de publicacion de Blindblock. Doble clic para empezar.
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\publicar.py %*
echo.
pause
