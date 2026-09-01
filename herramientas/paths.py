"""
Rutas centralizadas de MORGENSTERN.

Toda ruta del monorepo se resuelve desde aquí para evitar reconstrucciones
inline y garantizar consistencia entre TUI, servicios y motor.

A partir de v13.3 las rutas estructurales se resuelven mediante el
``WorkSchema`` activo del proyecto. Los wrappers legacy ``ruta_arco`` y
``ruta_capitulo`` han sido eliminados; usa ``ruta_nivel`` / ``ruta_nivel_hoja``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from herramientas.services import WorkSchema

ROOT_DIR = Path(os.getenv("MORGENSTERN_ROOT", Path(__file__).resolve().parents[1]))
PROYECTOS_DIR = ROOT_DIR / "proyectos"


def ruta_proyecto(slug: str) -> Path:
    """Devuelve la ruta base de un proyecto."""
    return PROYECTOS_DIR / slug


def _cargar_esquema(proyecto: str, root_dir: Path | None = None) -> WorkSchema:
    """Carga el esquema del proyecto."""
    from herramientas.services import cargar_esquema_proyecto

    return cargar_esquema_proyecto(proyecto, root_dir=root_dir or ROOT_DIR)


def ruta_nivel(proyecto: str, *slugs: str, root_dir: Path | None = None) -> Path:
    """Devuelve la ruta de un nivel según el WorkSchema del proyecto.

    Ejemplos:
        - novela: ruta_nivel("foo", "001_genesis", "001_despertar")
        - manual: ruta_nivel("bar", "001_parte", "001_cap", "001_sec")
    """
    schema = _cargar_esquema(proyecto, root_dir=root_dir)
    return schema.ruta_nivel(proyecto, *slugs, root_dir=root_dir or ROOT_DIR)


def ruta_nivel_hoja(proyecto: str, *slugs: str, root_dir: Path | None = None) -> Path:
    """Devuelve la ruta del nivel hoja si los slugs tienen la profundidad correcta.

    Args:
        proyecto: slug del proyecto.
        *slugs: slugs de cada nivel estructural, desde la raíz hasta la hoja.
        root_dir: directorio raíz opcional (para tests).

    Example:
        >>> ruta_nivel_hoja("mi_obra", "001_acto_1", "001_inicio")
        PosixPath('proyectos/mi_obra/arcos/001_acto_1/capitulos/001_inicio')
    """
    schema = _cargar_esquema(proyecto, root_dir=root_dir)
    if len(slugs) != len(schema.niveles):
        raise ValueError(
            f"El esquema '{schema.slug}' requiere {len(schema.niveles)} niveles, "
            f"se recibieron {len(slugs)}: {slugs}"
        )
    return schema.ruta_nivel(proyecto, *slugs, root_dir=root_dir or ROOT_DIR)


def ruta_contenedores_raiz(proyecto: str, root_dir: Path | None = None) -> Path:
    """Devuelve la carpeta raíz de contenedores según el esquema.

    Para novelas es ``proyectos/<slug>/arcos``; para manuales ``.../partes``.
    """
    schema = _cargar_esquema(proyecto, root_dir=root_dir)
    return ruta_proyecto(proyecto) / schema.nivel_raiz().plural


def ruta_personajes(proyecto: str) -> Path:
    """Devuelve la ruta de la carpeta de personajes."""
    return ruta_proyecto(proyecto) / "personajes"


def ruta_checkpoints(proyecto: str) -> Path:
    """Devuelve la ruta de la carpeta de checkpoints."""
    return ruta_proyecto(proyecto) / ".agentes" / "checkpoints"


def ruta_chat_nivel(proyecto: str, *slugs: str, sesion: str = "default") -> Path:
    """Devuelve la ruta de chat en el nivel hoja según el WorkSchema.

    Args:
        proyecto: slug del proyecto.
        *slugs: slugs de los niveles estructurales que llevan al nivel hoja.
        sesion: nombre de la sesión de chat.
    """
    base = ruta_nivel_hoja(proyecto, *slugs) / ".agentes"
    if sesion == "default":
        return base / "sesion_chat.json"
    return base / "chats" / f"{sesion}.json"


def ruta_chat(proyecto: str, arco: str, capitulo: str, sesion: str = "default") -> Path:
    """Devuelve la ruta de persistencia de una sesión de chat (wrapper legacy).

    Preferir ``ruta_chat_nivel`` para código nuevo que deba soportar otros
    esquemas estructurales.
    """
    return ruta_chat_nivel(proyecto, arco, capitulo, sesion=sesion)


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


def ruta_manifest_memoria(proyecto: str) -> Path:
    """Devuelve la ruta del manifiesto de distribución incremental.

    El manifiesto vive en ``.agentes/memoria/`` para que los artefactos de
    distribución puedan limpiarse sin perder el estado de caché incremental.
    """
    return ruta_memoria(proyecto) / "manifest.json"


def ruta_cache_audio() -> Path:
    """Devuelve la ruta base de caché de audio TTS."""
    return ROOT_DIR / "cache" / "audio"


def iter_niveles_hoja(
    proyecto: str, root_dir: Path | None = None
) -> Iterator[Path]:
    """Itera sobre las rutas de los niveles hoja del proyecto en orden.

    Para una novela devuelve las carpetas de capítulo; para un manual técnico
    las carpetas de sección; etc.
    """
    yield from (ruta for ruta, _ in iter_niveles_hoja_con_slugs(proyecto, root_dir=root_dir))


def iter_niveles_hoja_con_slugs(
    proyecto: str, root_dir: Path | None = None
) -> Iterator[tuple[Path, tuple[str, ...]]]:
    """Itera sobre los niveles hoja devolviendo ``(ruta, slugs)``.

    ``slugs`` es la tupla de slugs que identifica cada nivel hoja desde la
    raíz del proyecto. El orden es determinista (alfabético por nivel).

    Example:
        >>> for ruta, slugs in iter_niveles_hoja_con_slugs("mi_obra"):
        ...     print(ruta, slugs)
    """
    schema = _cargar_esquema(proyecto, root_dir=root_dir)
    yield from _iter_niveles_rec(
        proyecto, schema, 0, (), root_dir=root_dir or ROOT_DIR
    )


def _iter_niveles_rec(
    proyecto: str,
    schema: WorkSchema,
    depth: int,
    slugs: tuple[str, ...],
    root_dir: Path,
) -> Iterator[tuple[Path, tuple[str, ...]]]:
    if depth >= len(schema.niveles):
        return
    nivel = schema.niveles[depth]
    if depth == 0:
        ruta_cont = root_dir / "proyectos" / proyecto / nivel.plural
    else:
        carpeta_hijos_padre = schema.niveles[depth - 1].carpeta_hijos
        ruta_padre = schema.ruta_nivel(proyecto, *slugs, root_dir=root_dir)
        ruta_cont = ruta_padre / carpeta_hijos_padre if carpeta_hijos_padre else ruta_padre
    if not ruta_cont.exists():
        return
    for item in sorted(ruta_cont.iterdir()):
        if not item.is_dir():
            continue
        nuevos_slugs = slugs + (item.name,)
        if depth == len(schema.niveles) - 1:
            yield item, nuevos_slugs
        else:
            yield from _iter_niveles_rec(proyecto, schema, depth + 1, nuevos_slugs, root_dir)


def iter_contenedores_raiz(
    proyecto: str, root_dir: Path | None = None
) -> Iterator[Path]:
    """Itera sobre los contenedores del primer nivel estructural (arcos/partes/tomos)."""
    ruta = ruta_contenedores_raiz(proyecto, root_dir=root_dir)
    if not ruta.exists():
        return
    for item in sorted(ruta.iterdir()):
        if item.is_dir():
            yield item
