@echo off
setlocal enabledelayedexpansion
title Finango - Equity ^& Quant Desk

cd /d "%~dp0"

echo =========================================================================
echo  Finango ^| Equity ^& Quant Desk
echo =========================================================================
echo.

if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Python venv not found: venv\Scripts\python.exe
    pause
    exit /b 1
)

set "PORT="
for %%P in (8000 8080 8081 8082 8083 8084 8085) do (
    if not defined PORT (
        netstat -ano | findstr /R /C:":%%P .*LISTENING" >nul 2>&1
        if errorlevel 1 set "PORT=%%P"
    )
)
if not defined PORT (
    echo [ERROR] No free port found in range 8000 / 8080-8085.
    pause
    exit /b 1
)

echo [INFO] Starting Finango server on http://localhost:%PORT%/ ...
start "" "http://localhost:%PORT%/"
"venv\Scripts\python.exe" server.py

pause