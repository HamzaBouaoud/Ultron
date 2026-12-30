@echo off
rem Starts everything Ultron needs, then opens the app. Close in the app stops it all again.
cd /d "%~dp0"
rem Ultron.exe runs this with the word "hidden": then only the programs start, without windows.
set "WINDOW=/min"
if "%~1"=="hidden" set "WINDOW=/b"
set "APP=Ultron.exe"
if not exist "%APP%" set "APP=07_rust_app\src-tauri\target\release\ultron.exe"
if not exist "%APP%" (
  echo The app is not built yet. See 07_rust_app\README.md
  pause
  exit /b 1
)
rem Output goes to log files. Clicking in a window pauses a program that writes to it.
if not exist storage\logs mkdir storage\logs
curl -s -m 3 -o nul http://127.0.0.1:11434/api/version || start "Ultron local model" %WINDOW% cmd /c "ollama serve >storage\logs\ollama.log 2>&1"
curl -s -m 3 -o nul http://127.0.0.1:8765/health || start "Ultron service - keep open" %WINDOW% cmd /c "service\start_service.cmd >storage\logs\service.log 2>&1"
curl -s -m 3 -o nul http://127.0.0.1:5678/healthz || start "Ultron n8n - keep open" %WINDOW% cmd /c "03_n8n_workflow\start_n8n.cmd >storage\logs\n8n.log 2>&1"
echo Starting Ultron. The brain can need up to a minute more after the window opens.
for /l %%i in (1,1,90) do (
  curl -sf -m 3 -o nul http://127.0.0.1:8765/health && goto ready
  ping -n 2 127.0.0.1 >nul
)
echo Something did not start. The reason is in the storage\logs folder.
if "%~1"=="hidden" exit /b 1
pause
exit /b 1
:ready
rem The Discord bot starts only if it was set up. See 08_enhancements\discord\README.md
if exist 08_enhancements\discord\node_modules "%SystemRoot%\System32\findstr.exe" /r "^DISCORD_TOKEN=." .env >nul 2>nul && (
  curl -s -m 3 -o nul http://127.0.0.1:8766 || start "Ultron on Discord - keep open" %WINDOW% cmd /c "08_enhancements\discord\start_discord.cmd >storage\logs\discord.log 2>&1"
)
if "%~1"=="hidden" exit /b 0
rem The app must not start the programs a second time.
set "ULTRON_PROGRAMS=started"
start "" "%APP%"
