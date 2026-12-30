@echo off
rem Stops everything that start_ultron.cmd started: the app, the service, n8n, the local model and Discord.
rem The Close button runs this too. The "Hey Ultron" listener keeps running, wake_off.cmd stops that one.
taskkill /F /IM ultron.exe >nul 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0service\stop_all.ps1" >nul 2>nul
exit /b 0
