@echo off
rem Builds the app and puts it here as Ultron.exe. Close Ultron first.
cd /d "%~dp0"
if exist tools\env.ps1 (
  powershell -NoProfile -ExecutionPolicy Bypass -Command ". .\tools\env.ps1; Set-Location 07_rust_app\src-tauri; cargo build --release --features tauri/custom-protocol; exit $LASTEXITCODE"
) else (
  cargo build --release --features tauri/custom-protocol --manifest-path 07_rust_app\src-tauri\Cargo.toml
)
if errorlevel 1 exit /b 1
copy /y 07_rust_app\src-tauri\target\release\ultron.exe Ultron.exe >nul && echo Ready: %CD%\Ultron.exe
