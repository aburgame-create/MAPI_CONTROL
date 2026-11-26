@echo off
chcp 65001 > nul
REM Servidor de Mapi Control para la PC de la oficina. Lo lanza la tarea programada
REM «Mapi Control» al prender la PC (ver instalar_servicio.bat). Si se cae, se vuelve a levantar solo.
cd /d "%~dp0"
set "DATOS=C:\MapiControl\datos"
if exist .env for /f "usebackq tokens=1,* delims==" %%a in (".env") do if /i "%%a"=="MAPI_DATOS" set "DATOS=%%b"
if not exist "%DATOS%" mkdir "%DATOS%"
:inicio
echo [%date% %time%] Iniciando Mapi Control >> "%DATOS%\servidor.log"
".venv\Scripts\python.exe" manage.py servir >> "%DATOS%\servidor.log" 2>&1
echo [%date% %time%] El servidor se detuvo; se reinicia en 10 segundos >> "%DATOS%\servidor.log"
timeout /t 10 /nobreak > nul
goto inicio
