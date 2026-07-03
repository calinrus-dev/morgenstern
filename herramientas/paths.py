"""
Rutas centralizadas de MORGENSTERN.

Toda ruta del monorepo se resuelve desde aquí para evitar reconstrucciones
inline y garantizar consistencia entre TUI, servicios y motor.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(os.getenv("MORGENSTERN_ROOT", Path(__file__).resolve().parents[1]))
PROYECTOS_DIR = ROOT_DIR / "proyectos"


def ruta_proyecto(slug: str) -> Path:
    """Devuelve la ruta base de un proyecto."""
    return PROYECTOS_DIR / slug


def ruta_arco(proyecto: str, arco: str) -> Path:
    """Devuelve la ruta de un arco."""
    return ruta_proyecto(proyecto) / "arcos" / arco


def ruta_capitulo(proyecto: str, arco: str, capitulo: str) -> Path:
    """Devuelve la ruta de un capítulo."""
    return ruta_arco(proyecto, arco) / "capitulos" / capitulo


def ruta_personajes(proyecto: str) -> Path:
    """Devuelve la ruta de la carpeta de personajes."""
    return ruta_proyecto(proyecto) / "personajes"


def ruta_checkpoints(proyecto: str) -> Path:
    """Devuelve la ruta de la carpeta de checkpoints."""
    return ruta_proyecto(proyecto) / ".agentes" / "checkpoints"


def ruta_chat(proyecto: str, arco: str, capitulo: str, sesion: str = "default") -> Path:
    """Devuelve la ruta de persistencia de una sesión de chat."""
    base = ruta_capitulo(proyecto, arco, capitulo) / ".agentes"
    if sesion == "default":
        return base / "sesion_chat.json"
    return base / "chats" / f"{sesion}.json"


def ruta_system_prompt(proyecto: str | None = None) -> Path:
    """Devuelve la ruta del system prompt del agente TUI."""
    if proyecto:
        return ruta_proyecto(proyecto) / ".agentes" / "prompts" / "agente_tui.md"
    return ROOT_DIR / "herramientas" / "prompts" / "agente_tui.md"


def ruta_staging(proyecto: str, task_id: str | None = None) -> Path:
    """Devuelve la ruta base de staging o de una tarea concreta."""
    base = ruta_proyecto(proyecto) / ".agentes" / "staging"
    if task_id:
        return base / task_id
    return base


def ruta_memoria(proyecto: str) -> Path:
    """Devuelve la ruta base de la carpeta de memoria persistente del proyecto."""
    return ruta_proyecto(proyecto) / ".agentes" / "memoria"


def ruta_tareas(proyecto: str) -> Path:
    """Devuelve la ruta del registro persistente de tareas (JSONL)."""
    return ruta_memoria(proyecto) / "tareas.jsonl"


def ruta_estado_vuelo(proyecto: str) -> Path:
    """Devuelve la ruta de persistencia del estado de vuelo."""
    return ruta_memoria(proyecto) / "estado_vuelo.json"


def ruta_snapshot_aplicacion(proyecto: str, task_id: str) -> Path:
    """Devuelve la ruta del snapshot de una aplicación de artefacto."""
    return ruta_memoria(proyecto) / "snapshots" / task_id


def ruta_manifest_distribucion(proyecto: str) -> Path:
    """Devuelve la ruta del manifiesto de distribución incremental."""
    return ruta_proyecto(proyecto) / "distribucion" / "manifest.json"


def ruta_cache_audio() -> Path:
    """Devuelve la ruta base de caché de audio TTS."""
    return ROOT_DIR / "cache" / "audio"
