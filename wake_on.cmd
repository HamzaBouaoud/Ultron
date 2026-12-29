@echo off
rem Lets "Hey Ultron" open Ultron while it is closed. See 08_enhancements\README.md
cd /d "%~dp0"
start "" .venv\Scripts\pythonw.exe 08_enhancements\waker.py
ping -n 6 127.0.0.1 >nul
.venv\Scripts\python.exe 08_enhancements\waker.py status
echo.
echo Windows will show that the microphone is in use while Ultron is closed.
choice /c YN /m "Start this with Windows every time"
if errorlevel 2 goto end
.venv\Scripts\python.exe 08_enhancements\waker.py startup-on && echo It now starts with Windows.
:end
echo To turn everything off, run wake_off.cmd
pause
