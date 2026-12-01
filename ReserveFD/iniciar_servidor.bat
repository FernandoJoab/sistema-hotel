@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv 2>nul || py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo No se pudo crear el entorno de Python. Instala Python 3.12 desde python.org y vuelve a intentar.
  exit /b 1
)
if not exist ".venv\.listo" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
  echo listo> ".venv\.listo"
)
if /i "%1"=="preparar" exit /b 0

:inicio
echo [%date% %time%] Iniciando ReserveFD >> servidor.log
".venv\Scripts\python.exe" servidor.py >> servidor.log 2>&1
echo [%date% %time%] El servidor se detuvo; reiniciando en 5 segundos >> servidor.log
ping -n 6 127.0.0.1 >nul
goto inicio
