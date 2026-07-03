#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$script_dir"

echo "===================================================="
echo "   MORGENSTERN - INSTALADOR Y CONFIGURADOR"
echo "===================================================="

# 1. Verificar Python
PYTHON_CMD=""
if command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_CMD="python"
else
    echo "[ERROR] Python no esta instalado o no se encuentra en el PATH."
    echo "Por favor, instala Python 3.11 o superior."
    exit 1
fi

PY_MINOR=$($PYTHON_CMD -c 'import sys; print(sys.version_info.minor)')
PY_MAJOR=$($PYTHON_CMD -c 'import sys; print(sys.version_info.major)')
if [[ "$PY_MAJOR" -lt 3 || ("$PY_MAJOR" -eq 3 && "$PY_MINOR" -lt 11) ]]; then
    echo "[ERROR] Se requiere Python 3.11 o superior (detectado ${PY_MAJOR}.${PY_MINOR})."
    exit 1
fi

# 2. Aprovisionar FFmpeg si falta
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
    if [ ! -f "bin/ffmpeg" ]; then
        echo "[INFO] FFmpeg no detectado. Descargando compilacion estatica..."
        OS=$(uname -s)
        ARCH=$(uname -m)
        if [ "$OS" = "Darwin" ]; then
            echo "[WARN] macOS detectado. Instala FFmpeg con: brew install ffmpeg"
        else
            # Linux: usar build estatico de John Van Sickle.
            case "$ARCH" in
                x86_64) FFMPEG_URL="https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz" ;;
                aarch64|arm64) FFMPEG_URL="https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-arm64-static.tar.xz" ;;
                *) echo "[WARN] Arquitectura $ARCH no soportada para auto-provisioning. Instala FFmpeg manualmente."; FFMPEG_URL="" ;;
            esac
            if [ -n "$FFMPEG_URL" ]; then
                mkdir -p bin
                curl -L -o bin/ffmpeg.tar.xz "$FFMPEG_URL"
                tar -xf bin/ffmpeg.tar.xz -C bin
                FOLDER=$(find bin -maxdepth 1 -type d -name 'ffmpeg-*' | head -n 1)
                cp "$FOLDER/ffmpeg" bin/ffmpeg
                cp "$FOLDER/ffprobe" bin/ffprobe
                rm -rf "$FOLDER" bin/ffmpeg.tar.xz
                chmod +x bin/ffmpeg bin/ffprobe
                echo "FFMPEG_PATH=$script_dir/bin/ffmpeg" >> .env
                echo "FFPROBE_PATH=$script_dir/bin/ffprobe" >> .env
                echo "[OK] FFmpeg instalado localmente en bin/"
            fi
        fi
    fi
    export PATH="$script_dir/bin:$PATH"
fi

# 3. Crear Entorno Virtual
if [ ! -d ".venv" ]; then
    echo "[INFO] Creando entorno virtual (.venv)..."
    $PYTHON_CMD -m venv .venv
fi

# 4. Instalar Dependencias
echo "[INFO] Actualizando pip e instalando dependencias..."
.venv/bin/python -m pip install --upgrade pip || echo "[WARN] No se pudo actualizar pip; continuando."
.venv/bin/python -m pip install -e '.[dev,audio]'

# 5. Crear .env si no existe
if [ ! -f ".env" ]; then
    echo "[INFO] Creando archivo .env inicial a partir de plantilla..."
    cp .env.example .env
fi

# 6. Configurar hooks de Git
if [ -d ".git" ] && [ -d ".githooks" ]; then
    git config core.hooksPath .githooks
    echo "[OK] Hooks de Git configurados desde .githooks/"
fi

# 7. Ejecutar diagnostico
echo "[INFO] Ejecutando diagnostico del sistema..."
.venv/bin/morgen doctor
DOCTOR_CODE=$?

echo "===================================================="
if [ "$DOCTOR_CODE" -eq 0 ]; then
    echo "[OK] Entorno listo. Para iniciar la TUI, ejecuta:"
    echo "   morgenstern"
else
    echo "[AVISO] Entorno preparado, pero el diagnostico detecto problemas."
    echo "   Revisa los mensajes anteriores y ejecuta: morgen doctor"
fi
echo "===================================================="
