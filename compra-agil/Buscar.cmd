@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (python -m venv .venv) else (py -3 -m venv .venv)
  if errorlevel 1 goto fallo
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import playwright,fitz,docx,openpyxl,tzdata" >nul 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r requirements.txt
  if errorlevel 1 goto fallo
)
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" goto ejecutar
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" goto ejecutar
if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" goto ejecutar
if not exist ".venv\navegador.ok" (
  "%PY%" -m playwright install chromium
  if errorlevel 1 goto fallo
  echo listo> ".venv\navegador.ok"
)
:ejecutar
"%PY%" -X utf8 -u radar.py %*
if errorlevel 1 echo Hay datos pendientes o errores. Revisa el informe de esta ejecucion.
pause
exit /b
:fallo
echo Error de preparacion. Verifica Python 3.11 o posterior y la conexion.
pause
exit /b 1
