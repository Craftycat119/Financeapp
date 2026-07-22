@echo off
chcp 65001 >nul
cd /d %~dp0
echo Запуск "Личного финансового помощника"...
python desktop.py
if errorlevel 1 (
    echo.
    echo Что-то пошло не так. Убедитесь, что выполнено: pip install -r requirements-desktop.txt
    pause
)
