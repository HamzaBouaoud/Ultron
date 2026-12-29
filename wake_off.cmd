@echo off
rem Stops waiting for "Hey Ultron" and removes it from the Windows start.
cd /d "%~dp0"
.venv\Scripts\python.exe 08_enhancements\waker.py stop
.venv\Scripts\python.exe 08_enhancements\waker.py startup-off && echo It no longer starts with Windows.
pause
