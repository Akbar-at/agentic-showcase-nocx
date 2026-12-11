@echo off
REM Start the STEVIA console (Windows). Usage: run_console.bat [port]
cd /d %~dp0
set PORT=%1
if "%PORT%"=="" set PORT=8800
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
uvicorn console.server:app --host 127.0.0.1 --port %PORT%
