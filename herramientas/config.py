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
load_dotenv(override=False)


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

# ─────────────────────────────────────────────────────────────
# HERRAMIENTAS EXTERNAS
# ─────────────────────────────────────────────────────────────
FFMPEG_PATH = Path(os.getenv("FFMPEG_PATH") or "ffmpeg")
FFPROBE_PATH = Path(os.getenv("FFPROBE_PATH") or "ffprobe")

# ─────────────────────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────────────────────
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FILE = Path(os.getenv("MORGENSTERN_LOG_FILE", LOG_DIR / "morgenstern.log"))


# ─────────────────────────────────────────────────────────────
# PROVEEDORES
# ─────────────────────────────────────────────────────────────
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

    logging.basicConfig(
        level=effective_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(effective_file, encoding="utf-8"),
        ],
    )
