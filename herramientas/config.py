"""Configuración centralizada de MORGENSTERN.

Este módulo es el único punto de carga de variables de entorno y rutas del
monorepo. Debe importarse al arrancar cualquier entry point (CLI, TUI, tests
globales) antes que cualquier otro módulo de negocio.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

# Carga única y no destructiva del entorno. Los módulos importables no deben
# volver a llamar a load_dotenv.
if os.getenv("MORGENSTERN_ROOT"):
    load_dotenv(Path(os.environ["MORGENSTERN_ROOT"]) / ".env", override=False)
else:
    load_dotenv(override=False)


LOG_FORMAT = os.getenv("MORGENSTERN_LOG_FORMAT", "text").lower()


# ─────────────────────────────────────────────────────────────
# RUTAS
# ─────────────────────────────────────────────────────────────
ROOT_DIR = Path(
    os.getenv("MORGENSTERN_ROOT", Path(__file__).resolve().parents[1])
)
PROYECTOS_DIR = ROOT_DIR / "proyectos"
LOG_DIR = Path(os.getenv("MORGENSTERN_LOG_DIR", ROOT_DIR / "logs"))
CACHE_DIR = Path(os.getenv("MORGENSTERN_CACHE_DIR", ROOT_DIR / "cache"))

# python-dotenv no expande variables; si la env está vacía usamos un default.
_default_dist = ROOT_DIR / "distribucion"
DEFAULT_DIST_DIR = Path(
    os.getenv("DEFAULT_DIST_DIR") or _default_dist
)

def _resolver_ruta_binario(nombre: str) -> Path:
    """Resuelve la ruta de un binario externo.

    Orden de prioridad:
      1. Variable de entorno específica (``FFMPEG_PATH``, ``FFPROBE_PATH``).
      2. Binario empaquetado en ``ROOT_DIR/bin/`` (con extensión ``.exe`` en Windows).
      3. Comando disponible en ``PATH`` vía ``shutil.which``.
    """
    env = os.getenv(f"{nombre.upper()}_PATH", "").strip()
    if env:
        return Path(env)

    import shutil
    import sys

    sufijo = ".exe" if sys.platform == "win32" else ""
    ruta_empaquetada = ROOT_DIR / "bin" / f"{nombre}{sufijo}"
    if ruta_empaquetada.exists():
        return ruta_empaquetada

    encontrado = shutil.which(nombre)
    return Path(encontrado) if encontrado else Path(nombre)


# ─────────────────────────────────────────────────────────────
# HERRAMIENTAS EXTERNAS
# ─────────────────────────────────────────────────────────────
FFMPEG_PATH = _resolver_ruta_binario("ffmpeg")
FFPROBE_PATH = _resolver_ruta_binario("ffprobe")

# ─────────────────────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────────────────────
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FILE = Path(os.getenv("MORGENSTERN_LOG_FILE", LOG_DIR / "morgenstern.log"))


# ─────────────────────────────────────────────────────────────
# PROVEEDORES
# ─────────────────────────────────────────────────────────────
OPENAI_ENDPOINT = "https://api.openai.com/v1"
EDITORIAL_MODEL = "gpt-6.1-terra"
EDITORIAL_MODELS = (EDITORIAL_MODEL, "gpt-5.4-mini", "gpt-4.1-mini")


def get_llm_provider(default: str = "mock") -> str:
    """Devuelve el proveedor de LLM configurado."""
    return os.getenv("LLM_PROVIDER", default) or default


def get_llm_model(default: str = "kimi-k1-256k") -> str:
    """Devuelve el modelo de LLM configurado."""
    return os.getenv("LLM_MODEL", default) or default


def get_embedding_provider() -> str | None:
    """Devuelve el proveedor de embeddings configurado, o None para TF-IDF."""
    return os.getenv("EMBEDDING_PROVIDER") or None


# ─────────────────────────────────────────────────────────────
# UTILIDADES DE CONFIGURACIÓN
# ─────────────────────────────────────────────────────────────
def configurar_logging(
    level: str | None = None,
    log_file: Path | str | None = None,
) -> None:
    """Configura el logging raíz de la aplicación.

    No debe llamarse desde módulos importables; solo desde entry points.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    effective_level = (level or LOG_LEVEL).upper()
    effective_file = Path(log_file or LOG_FILE)

    if LOG_FORMAT == "json":
        from herramientas.services import JsonFormatter

        formatter: logging.Formatter = JsonFormatter()
    else:
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    file_handler = logging.FileHandler(effective_file, encoding="utf-8")
    file_handler.setFormatter(formatter)

    logging.basicConfig(
        level=effective_level,
        handlers=[stream_handler, file_handler],
        force=True,
    )
