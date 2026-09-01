FROM python:3.11-slim

# Evitar prompts interactivos de apt y mejorar comportamiento de Python.
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Dependencias del sistema: FFmpeg, compiladores, SQLite y Git.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    build-essential \
    sqlite3 \
    git \
    && rm -rf /var/lib/apt/lists/*

# Crear usuario no privilegiado para ejecutar la aplicación.
RUN groupadd -r morgen && useradd -r -g morgen -m -d /home/morgen morgen

WORKDIR /home/morgen/app

# Copiar el paquete antes de instalarlo: la versión dinámica se obtiene desde
# herramientas.__version__ durante la construcción.
COPY pyproject.toml README.md ./
COPY herramientas/ ./herramientas/

# Instalar el paquete con soporte de audio para producción.
RUN pip install --no-cache-dir ".[audio]"

# Asegurar que los directorios de runtime existan y pertenezcan al usuario.
RUN mkdir -p logs cache modelos/tts proyectos \
    && chown -R morgen:morgen /home/morgen/app

# Variables de entorno por defecto para el contenedor.
ENV MORGENSTERN_ROOT=/home/morgen/app
ENV FFMPEG_PATH=/usr/bin/ffmpeg
ENV FFPROBE_PATH=/usr/bin/ffprobe

# Healthcheck basado en el diagnostico del CLI.
HEALTHCHECK --interval=60s --timeout=15s --start-period=30s --retries=3 \
    CMD morgen doctor --json --offline >/dev/null || exit 1

USER morgen

ENTRYPOINT ["morgen"]
CMD ["doctor"]
