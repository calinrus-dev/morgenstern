FROM rust:slim-bookworm AS native-builder
WORKDIR /build
COPY herramientas/native/Cargo.toml herramientas/native/Cargo.lock ./
COPY herramientas/native/src ./src
RUN cargo build --release --locked

FROM python:3.11-slim-bookworm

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

# Los modelos TTS/embeddings son opt-in, también en contenedores.
ARG MORGENSTERN_EXTRAS=""
RUN if [ -n "$MORGENSTERN_EXTRAS" ]; then \
        pip install --no-cache-dir ".[${MORGENSTERN_EXTRAS}]"; \
    else pip install --no-cache-dir .; fi

COPY --from=native-builder /build/target/release/morgenstern-native ./bin/morgenstern-native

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
