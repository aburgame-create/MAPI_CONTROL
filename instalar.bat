@echo off
chcp 65001 > nul
REM Prepara Mapi Control en esta PC. Se ejecuta una vez (y otra vez tras cada actualizacion).
cd /d "%~dp0"
if not exist .venv (
  echo Creando el entorno de Python...
  py -3 -m venv .venv || python -m venv .venv
)
call .venv\Scripts\activate.bat

REM Carpeta de datos fuera del codigo (base de datos, respaldos y Excel subidos).
REM Se puede cambiar con MAPI_DATOS en el archivo .env
set "DATOS=C:\MapiControl\datos"
if exist .env for /f "usebackq tokens=1,* delims==" %%a in (".env") do if /i "%%a"=="MAPI_DATOS" set "DATOS=%%b"
if not exist "%DATOS%" mkdir "%DATOS%"
echo Carpeta de datos: %DATOS%
REM Si ya existia una base de prueba dentro de la carpeta del codigo, se mueve a la carpeta de datos.
if exist db.sqlite3 if not exist "%DATOS%\db.sqlite3" (
  echo Moviendo la base de datos de prueba a %DATOS% ...
  move db.sqlite3 "%DATOS%\db.sqlite3" > nul
)
if exist secret_key.txt if not exist "%DATOS%\secret_key.txt" move secret_key.txt "%DATOS%\secret_key.txt" > nul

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
