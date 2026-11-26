@echo off
chcp 65001 > nul
REM Abre Mapi Control en modo prueba. Deja esta ventana abierta mientras lo usas.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo Abre en el navegador:  http://localhost:8000
echo Para cerrar el sistema, cierra esta ventana o presiona Ctrl+C.
python manage.py runserver 0.0.0.0:8000
