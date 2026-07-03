FROM python:3.11-slim

# Evitar prompts interactivos de apt.
ENV DEBIAN_FRONTEND=noninteractive

# Instalar dependencias del sistema: FFmpeg, compiladores, SQLite y Git.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    ffprobe \
    build-essential \
    sqlite3 \
    git \
    && rm -rf /var/lib/apt/lists/*

# Crear usuario no privilegiado para ejecutar la aplicación.
RUN groupadd -r morgen && useradd -r -g morgen -m -d /home/morgen morgen

WORKDIR /home/morgen/app

# Copiar metadatos de instalación primero para aprovechar la caché de Docker.
COPY pyproject.toml README.md ./

# Instalar el paquete con soporte de audio para producción.
RUN pip install --no-cache-dir -e ".[audio]"

# Copiar el código del monorepo.
COPY herramientas/ ./herramientas/
COPY proyectos/ ./proyectos/

# Ajustar permisos y cambiar al usuario no-root.
RUN chown -R morgen:morgen /home/morgen/app
USER morgen

# Variables de entorno por defecto para el contenedor.
ENV MORGENSTERN_ROOT=/home/morgen/app
ENV FFMPEG_PATH=/usr/bin/ffmpeg
ENV FFPROBE_PATH=/usr/bin/ffprobe

ENTRYPOINT ["morgen"]
CMD ["doctor"]
