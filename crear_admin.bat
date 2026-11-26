@echo off
chcp 65001 > nul
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo Crea el usuario Administrador (el correo se puede dejar vacio).
python manage.py createsuperuser
pause
