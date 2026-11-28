@echo off
chcp 65001 > nul
REM Instala una version nueva en la PC de la oficina, despues de bajarla con GitHub Desktop (Pull).
REM Hace un respaldo antes, actualiza librerias y base de datos, y reinicia el servidor.
REM Ejecutar como administrador (para poder reiniciar el servidor).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo Haciendo un respaldo antes de actualizar...
python manage.py respaldar || goto error
pip install -r requirements.txt > nul || goto error
python manage.py migrate || goto error
python manage.py collectstatic --noinput > nul || goto error
call .venv\Scripts\deactivate.bat
schtasks /query /tn "Mapi Control" > nul 2>&1 && (
  echo Reiniciando el servidor...
  rem servidor.bat vuelve a levantar Python solo, ya con la version nueva.
  powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*manage.py servir*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" > nul 2>&1
)
echo Listo.
pause
exit /b 0
:error
echo Algo fallo. No se cambio nada en los datos; el respaldo esta en la carpeta de respaldos.
pause
exit /b 1
