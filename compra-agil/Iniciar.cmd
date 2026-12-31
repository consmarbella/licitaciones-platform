@echo off
cd /d "%~dp0"
if not exist "panel.py" (
  echo Extrae todo el ZIP antes de iniciar.
  pause
  exit /b 1
)
where py >nul 2>nul
if errorlevel 1 (
  python -X utf8 panel.py
) else (
  py -3 -X utf8 panel.py
)
if errorlevel 1 (
  echo Comprueba que tienes Python 3.11 o posterior instalado.
  pause
)
