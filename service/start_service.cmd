@echo off
rem Starts Ultron's local service at http://127.0.0.1:8765
cd /d "%~dp0.."
.venv\Scripts\python.exe -m uvicorn service.app:app --host 127.0.0.1 --port 8765 --no-access-log
