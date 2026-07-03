@echo off
setlocal enabledelayedexpansion

echo ====================================================
echo    MORGENSTERN - INSTALADOR Y CONFIGURADOR
echo ====================================================

:: 1. Verificar Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python no esta instalado o no se encuentra en el PATH.
    echo Por favor, instala Python 3.11 o superior.
    pause
    exit /b 1
)

for /f "tokens=2 delims=." %%v in ('python -V 2^>^&1') do set PY_MINOR=%%v
if %PY_MINOR% lss 11 (
    echo [ERROR] Se requiere Python 3.11 o superior.
    pause
    exit /b 1
)

:: 2. Aprovisionar FFmpeg si falta
where ffmpeg >nul 2>&1
where ffprobe >nul 2>&1
if %errorlevel% neq 0 (
    if not exist "bin\ffmpeg.exe" (
        echo [INFO] FFmpeg no detectado. Descargando compilacion estatica para Windows...
        powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile 'ffmpeg.zip'"
        if exist ffmpeg.zip (
            echo [INFO] Descomprimiendo FFmpeg...
            powershell -Command "Expand-Archive -Path 'ffmpeg.zip' -DestinationPath 'bin_temp' -Force"
            if not exist bin mkdir bin
            for /d %%D in (bin_temp\ffmpeg-*) do (
                copy "%%D\bin\ffmpeg.exe" bin\ >nul
                copy "%%D\bin\ffprobe.exe" bin\ >nul
            )
            rmdir /s /q bin_temp
            del ffmpeg.zip
            echo FFMPEG_PATH=%CD%\bin\ffmpeg.exe>> .env
            echo FFPROBE_PATH=%CD%\bin\ffprobe.exe>> .env
            echo [OK] FFmpeg instalado localmente en bin\
        ) else (
            echo [WARN] No se pudo descargar FFmpeg. Instalalo manualmente desde https://www.gyan.dev/ffmpeg/builds/
        )
    )
    set "PATH=%CD%\bin;%PATH%"
)

:: 3. Crear Entorno Virtual
if not exist .venv (
    echo [INFO] Creando entorno virtual (.venv)...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERROR] No se pudo crear el entorno virtual.
        pause
        exit /b 1
    )
)

:: 4. Instalar Dependencias
echo [INFO] Actualizando pip e instalando dependencias...
.venv\Scripts\python.exe -m pip install --upgrade pip
if %errorlevel% neq 0 (
    echo [WARN] No se pudo actualizar pip; continuando con la instalacion.
)

.venv\Scripts\python.exe -m pip install -e .[dev,audio]
if %errorlevel% neq 0 (
    echo [ERROR] Fallo la instalacion de dependencias.
    pause
    exit /b 1
)

:: 5. Crear .env si no existe
if not exist .env (
    echo [INFO] Creando archivo .env inicial a partir de plantilla...
    copy .env.example .env >nul
)

:: 6. Configurar hooks de Git
if exist .git (
    if exist .githooks (
        git config core.hooksPath .githooks
        echo [OK] Hooks de Git configurados desde .githooks\
    )
)

:: 7. Ejecutar diagnostico
echo [INFO] Ejecutando diagnostico del sistema...
.venv\Scripts\morgen doctor
set DOCTOR_CODE=%errorlevel%

echo ====================================================
if %DOCTOR_CODE% equ 0 (
    echo [OK] Entorno listo. Para iniciar la TUI, ejecuta:
    echo    morgenstern
) else (
    echo [AVISO] Entorno preparado, pero el diagnostico detecto problemas.
    echo    Revisa los mensajes anteriores y ejecuta: morgen doctor
)
echo ====================================================
pause
