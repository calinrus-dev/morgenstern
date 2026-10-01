#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$script_dir"

echo "===================================================="
echo "   MORGENSTERN - INSTALADOR Y CONFIGURADOR"
echo "===================================================="
echo ""
echo "Este asistente prepara MORGENSTERN para usar desde"
echo "cualquier carpeta. Necesitas Python 3.11+ y, idealmente,"
echo "una API Key de Kimi (Moonshot AI)."
echo ""

# --- 1. Verificar Python ---------------------------------------------------
PYTHON_CMD=""
if command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_CMD="python"
else
    echo "[ERROR] Python no esta instalado o no se encuentra en el PATH."
    echo "Por favor, instala Python 3.11 o superior desde https://python.org"
    exit 1
fi

PY_MINOR=$($PYTHON_CMD -c 'import sys; print(sys.version_info.minor)')
PY_MAJOR=$($PYTHON_CMD -c 'import sys; print(sys.version_info.major)')
if [[ "$PY_MAJOR" -lt 3 || ("$PY_MAJOR" -eq 3 && "$PY_MINOR" -lt 11) ]]; then
    echo "[ERROR] Se requiere Python 3.11 o superior (detectado ${PY_MAJOR}.${PY_MINOR})."
    exit 1
fi

echo "[OK] Detectado Python ${PY_MAJOR}.${PY_MINOR}"

# --- 2. Crear entorno virtual ----------------------------------------------
if [ ! -d ".venv" ]; then
    echo "[INFO] Creando entorno virtual (.venv)..."
    $PYTHON_CMD -m venv .venv
else
    echo "[OK] Entorno virtual ya existe."
fi

# --- 3. Instalar dependencias ----------------------------------------------
echo "[INFO] Actualizando pip e instalando dependencias..."
.venv/bin/python -m pip install --upgrade pip || echo "[WARN] No se pudo actualizar pip; continuando."
.venv/bin/python -m pip install -e ".[${MORGENSTERN_INSTALL_EXTRAS:-dev}]"

# El núcleo nativo es opcional en el CLI; no se compila al arrancar el motor.
if [[ "${MORGENSTERN_BUILD_NATIVE:-0}" == "1" ]]; then
    cargo build --release --locked --manifest-path herramientas/native/Cargo.toml
    mkdir -p bin
    install -m 755 herramientas/native/target/release/morgenstern-native bin/morgenstern-native
fi

# --- 4. Aprovisionar FFmpeg ------------------------------------------------
if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
    echo "[OK] FFmpeg detectado en PATH."
elif [ -f "bin/ffmpeg" ] && [ -f "bin/ffprobe" ]; then
    echo "[OK] FFmpeg detectado localmente en bin/."
    export PATH="$script_dir/bin:$PATH"
else
    echo "[INFO] FFmpeg no detectado. Descargando compilacion estatica..."
    OS=$(uname -s)
    ARCH=$(uname -m)
    if [ "$OS" = "Darwin" ]; then
        echo "[WARN] macOS detectado. Instala FFmpeg con: brew install ffmpeg"
    else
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
            export PATH="$script_dir/bin:$PATH"
            echo "[OK] FFmpeg instalado localmente en bin/"
        fi
    fi
fi

# --- 5. Crear / actualizar .env --------------------------------------------
if [ ! -f ".env" ]; then
    echo "[INFO] Creando archivo .env inicial..."
    cp .env.example .env
fi

.venv/bin/python -m herramientas.setup_assistant --actualizar-env --env .env

# --- 6. Configurar hooks de Git --------------------------------------------
if [ -d ".git" ] && [ -d ".githooks" ]; then
    git config core.hooksPath .githooks
    echo "[OK] Hooks de Git configurados."
fi

# --- 7. Asistente de configuracion si falta API key ------------------------
if ! .venv/bin/python -m herramientas.setup_assistant --falta-llm --env .env; then
    echo "[INFO] Falta configurar el proveedor de LLM."
    echo "[INFO] Ejecutando 'morgen config' ahora..."
    .venv/bin/morgen config
fi

# --- 8. Diagnostico --------------------------------------------------------
echo ""
echo "[INFO] Ejecutando diagnostico del sistema..."
DOCTOR_CODE=0
.venv/bin/morgen doctor || DOCTOR_CODE=$?

# --- 9. Ofrecer instalacion global -----------------------------------------
if [ "$DOCTOR_CODE" -eq 0 ]; then
    echo ""
    read -p "Quieres poder escribir 'morgenstern' desde cualquier carpeta? (s/N): " respuesta
    if [[ "$respuesta" =~ ^[Ss]$ ]]; then
        mkdir -p "$HOME/.local/bin"
        cat > "$HOME/.local/bin/morgenstern" <<EOF
#!/bin/sh
exec "$script_dir/.venv/bin/morgenstern" "\$@"
EOF
        chmod +x "$HOME/.local/bin/morgenstern"
        cat > "$HOME/.local/bin/morgen" <<EOF
#!/bin/sh
exec "$script_dir/.venv/bin/morgen" "\$@"
EOF
        chmod +x "$HOME/.local/bin/morgen"
        echo "[OK] Wrappers creados en $HOME/.local/bin"
        echo "    Asegurate de que \$HOME/.local/bin este en tu PATH."
    fi
fi

# --- 10. Resumen final -----------------------------------------------------
echo ""
echo "===================================================="
if [ "$DOCTOR_CODE" -eq 0 ]; then
    echo "[OK] MORGENSTERN esta listo."
    echo ""
    echo "Comandos disponibles:"
    echo "   morgenstern      - Abrir la interfaz TUI"
    echo "   morgen doctor    - Diagnostico"
    echo "   morgen config    - Reconfigurar"
else
    echo "[AVISO] Entorno preparado, pero el diagnostico detecto problemas."
    echo "   Ejecuta: morgen doctor"
fi
echo "===================================================="
