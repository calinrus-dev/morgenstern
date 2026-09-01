: ============================================================
:    MORGENSTERN - INSTALADOR Y CONFIGURADOR (Windows)
: ============================================================
:
:  Este script ejecuta setup.ps1 con la politica de ejecucion
:  adecuada. La logica real vive en setup.ps1.
:
:  Ejecutar:  setup.bat
: ============================================================

@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ============================================================
echo    MORGENSTERN - INSTALADOR Y CONFIGURADOR
echo ============================================================
echo.

:: Ejecutar PowerShell con bypass de politicas para este script.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "setup.ps1" %*

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] La instalacion no se completo.
    pause
    exit /b 1
)

exit /b 0
