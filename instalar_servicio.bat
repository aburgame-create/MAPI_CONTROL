@echo off
chcp 65001 > nul
REM Deja Mapi Control funcionando solo en la PC de la oficina:
REM  - arranca al prender la PC, aunque nadie haya iniciado sesion;
REM  - se puede abrir desde otras PCs de la red;
REM  - modo oficina (MAPI_DEBUG=0).
REM Ejecutar con clic derecho > "Ejecutar como administrador", despues de instalar.bat y crear_admin.bat.
cd /d "%~dp0"
net session > nul 2>&1
if errorlevel 1 (
  echo Este archivo se debe ejecutar como administrador:
  echo clic derecho sobre instalar_servicio.bat ^> "Ejecutar como administrador".
  pause
  exit /b 1
)
if not exist .venv (
  echo Primero ejecuta instalar.bat
  pause
  exit /b 1
)
set "PUERTO=8000"
set "DATOS=C:\MapiControl\datos"
if exist .env for /f "usebackq tokens=1,* delims==" %%a in (".env") do if /i "%%a"=="MAPI_DATOS" set "DATOS=%%b"
if exist .env for /f "usebackq tokens=1,* delims==" %%a in (".env") do if /i "%%a"=="MAPI_PUERTO" set "PUERTO=%%b"

REM Modo oficina: si no hay .env, se crea con MAPI_DEBUG=0.
if not exist .env (
  echo MAPI_DEBUG=0> .env
  echo Se creo el archivo .env con MAPI_DEBUG=0
) else (
  findstr /i /b "MAPI_DEBUG" .env > nul || echo MAPI_DEBUG=0>> .env
)

echo Preparando archivos de la pantalla...
".venv\Scripts\python.exe" manage.py collectstatic --noinput > nul || goto error
".venv\Scripts\python.exe" manage.py migrate || goto error

echo Creando la tarea "Mapi Control" que arranca al prender la PC...
schtasks /create /tn "Mapi Control" /tr "\"%~dp0servidor.bat\"" /sc onstart /ru SYSTEM /rl HIGHEST /f || goto error

echo Abriendo el puerto %PUERTO% en el firewall de Windows (solo red local)...
netsh advfirewall firewall delete rule name="Mapi Control" > nul 2>&1
netsh advfirewall firewall add rule name="Mapi Control" dir=in action=allow protocol=TCP localport=%PUERTO% profile=private,domain > nul || goto error

echo Iniciando Mapi Control...
schtasks /end /tn "Mapi Control" > nul 2>&1
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*manage.py servir*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" > nul 2>&1
schtasks /run /tn "Mapi Control" > nul || goto error
timeout /t 8 /nobreak > nul
echo.
echo Listo. Mapi Control queda funcionando y arrancara solo cada vez que se prenda esta PC.
echo Direcciones para abrirlo:
findstr /c:"http://" "%DATOS%\servidor.log"
echo (Si la IP de esta PC cambia, pide que en el router quede siempre la misma.)
echo Registro del servidor: %DATOS%\servidor.log
pause
exit /b 0
:error
echo.
echo Algo fallo. Copia el mensaje de arriba y envialo para revisarlo.
pause
exit /b 1
