@echo off
rem Teaches Ultron your own "Hey Ultron". See 08_enhancements\README.md
cd /d "%~dp0"
.venv\Scripts\python.exe 08_enhancements\waker.py stop >nul
.venv\Scripts\python.exe -W ignore 08_enhancements\teach.py
start "" .venv\Scripts\pythonw.exe 08_enhancements\waker.py
echo.
echo Ultron is listening for its name again.
pause
