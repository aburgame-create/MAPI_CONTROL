@echo off
chcp 65001 > nul
REM Quita el arranque automático de Mapi Control (no borra los datos).
REM Ejecutar como administrador.
cd /d "%~dp0"
net session > nul 2>&1
if errorlevel 1 (
  echo Ejecuta este archivo como administrador.
  pause
  exit /b 1
)
schtasks /end /tn "Mapi Control" > nul 2>&1
schtasks /delete /tn "Mapi Control" /f
netsh advfirewall firewall delete rule name="Mapi Control" > nul 2>&1
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*manage.py servir*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" > nul 2>&1
echo Listo. Mapi Control ya no arranca solo. Los datos siguen en C:\MapiControl\datos.
pause
