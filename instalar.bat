@echo off
chcp 65001 > nul
REM Prepara Mapi Control en esta PC. Se ejecuta una vez (y otra vez tras cada actualizacion).
cd /d "%~dp0"
if not exist .venv (
  echo Creando el entorno de Python...
  py -3 -m venv .venv || python -m venv .venv
)
call .venv\Scripts\activate.bat
echo Instalando librerias...
python -m pip install --upgrade pip > nul
pip install -r requirements.txt || goto error
echo Preparando la base de datos...
python manage.py migrate || goto error
echo.
echo Listo. Si es la primera vez, crea el usuario administrador con:  crear_admin.bat
pause
exit /b 0
:error
echo.
echo Algo fallo. Copia el mensaje de arriba y envialo para revisarlo.
pause
exit /b 1
