@echo off
chcp 65001 > nul
REM Corre las pruebas automaticas. Todas deben decir OK.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python manage.py test
pause
