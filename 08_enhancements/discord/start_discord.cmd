@echo off
rem Starts Ultron's Discord bot. Ultron's service and n8n must be running, see start_ultron.cmd
cd /d "%~dp0"
if not exist node_modules (
  echo Run this first:  npm install --prefix 08_enhancements\discord --ignore-scripts
  exit /b 1
)
node bot.mjs
