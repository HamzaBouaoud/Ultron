@echo off
rem Loads the workflow and the local addresses into n8n, then publishes it. No key is stored in n8n.
rem Stop n8n before running this, and start it again afterwards.
cd /d "%~dp0.."
set "N8N_USER_FOLDER=%CD%\storage\n8n"
set "N8N=tools\n8n\node_modules\.bin\n8n.cmd"
call %N8N% import:credentials --input=03_n8n_workflow\connections.json || exit /b 1
call %N8N% import:workflow --input=03_n8n_workflow\workflow.json || exit /b 1
call %N8N% publish:workflow --id=ultronBrain00001 || exit /b 1
