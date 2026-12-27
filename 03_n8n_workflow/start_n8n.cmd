@echo off
rem Starts n8n for Ultron at http://localhost:5678 and keeps its data in storage\n8n
cd /d "%~dp0.."
set "N8N_USER_FOLDER=%CD%\storage\n8n"
set "N8N_LISTEN_ADDRESS=127.0.0.1"
set "N8N_DIAGNOSTICS_ENABLED=false"
rem Past runs contain messages and images, so n8n deletes them after a day.
set "EXECUTIONS_DATA_MAX_AGE=24"
rem n8n's own time zone rules can be out of date, so use the hour that Windows shows.
for /f "usebackq" %%z in (`powershell -NoProfile -Command "$h = -[TimeZoneInfo]::Local.GetUtcOffset((Get-Date)).TotalHours; if ($h -eq [int]$h) { 'Etc/GMT{0:+0;-0;+0}' -f $h }"`) do set "TZ=%%z"
if not exist "%N8N_USER_FOLDER%" mkdir "%N8N_USER_FOLDER%"
call tools\n8n\node_modules\.bin\n8n.cmd start
