"""Ejecución de herramientas de escritura en staging."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

from herramientas import paths as paths_mod
from herramientas.services.artifact_service import ArtifactService, ultima_version_texto
from herramientas.services.models import HumanConfirmationRequiredError
from herramientas.services.tooling.errors import ToolRegistryError
from herramientas.services.tooling.security import (
    validar_ruta_staging,
    validar_tamano_staging,
)
from herramientas.utils.validation import validar_slug


def tool_edit_staging(
    task_id: str,
    contenido: str,
    proyecto: str,
    artifact_service: ArtifactService,
) -> str:
    """Escribe contenido en un artefacto existente de staging.

    Args:
        task_id: Identificador del artefacto.
        contenido: Nuevo contenido Markdown.
        proyecto: Slug del proyecto activo.
        artifact_service: Servicio de artefactos inyectado.

    Returns:
        Mensaje de confirmación.
    """
    if not task_id:
        raise ToolRegistryError("El parámetro 'task_id' es obligatorio.")
    validar_tamano_staging(contenido)

    try:
        artifact = artifact_service.cargar(task_id)
    except Exception as exc:
        raise ToolRegistryError(
            f"No se encontró el artefacto '{task_id}': {exc}"
        ) from exc

    ruta_texto = artifact.ruta_staging / "texto.md"
    staging_esperado = paths_mod.ruta_staging(proyecto)
    validar_ruta_staging(ruta_texto, staging_esperado)

    ruta_texto.write_text(contenido, encoding="utf-8")
    return f"Artefacto '{task_id}' actualizado en staging ({len(contenido)} caracteres)."


def generar_diff_preview(
    proyecto: str,
    slugs: tuple[str, ...],
    contenido_nuevo: str,
) -> str:
    """Genera un diff reducido entre la última versión existente y el nuevo contenido."""
    ruta_cap = paths_mod.ruta_nivel_hoja(proyecto, *slugs)
    ultima = ultima_version_texto(ruta_cap)
    if ultima is None:
        return "[Nuevo capítulo; no hay versión anterior para comparar.]"
    original = ultima.read_text(encoding="utf-8").splitlines(keepends=True)
    nuevo = contenido_nuevo.splitlines(keepends=True)
    diff = list(
        difflib.unified_diff(
            original,
            nuevo,
            fromfile=ultima.name,
            tofile="staging",
            lineterm="",
            n=2,
        )
    )
    if not diff:
        return "[Sin cambios respecto a la última versión.]"
    return "".join(diff[:200])


def guardar_diff_preview(proyecto: str, task_id: str, preview: str) -> Path:
    """Persiste el diff de confirmación en memoria para revisión posterior."""
    ruta_dir = paths_mod.ruta_memoria(proyecto) / "pending_diffs"
    ruta_dir.mkdir(parents=True, exist_ok=True)
    ruta = ruta_dir / f"{task_id}.diff"
    ruta.write_text(preview, encoding="utf-8")
    return ruta


async def tool_create_artifact(
    slugs: tuple[str, ...] | list[str] | None = None,
    *,
    tipo: str = "",
    contenido: str = "",
    descripcion: str = "",
    proyecto: str,
    artifact_service: ArtifactService,
    arco: str | None = None,
    capitulo: str | None = None,
) -> str:
    """Crea un artefacto en staging y pausa para confirmación humana.

    Args:
        slugs: Slugs de los niveles estructurales desde la raíz hasta la hoja
            (argumento principal; soporta esquemas multinivel).
        tipo: Tipo de artefacto.
        contenido: Contenido Markdown.
        descripcion: Descripción corta opcional.
        proyecto: Slug del proyecto activo.
        artifact_service: Servicio de artefactos inyectado.
        arco: Slug del arco (firma legacy para novelas de dos niveles).
        capitulo: Slug del capítulo (firma legacy).

    Returns:
        Nunca retorna normalmente; lanza `HumanConfirmationRequiredError`.
    """
    if slugs is None:
        # Compatibilidad legacy con la firma arco/capitulo (novelas).
        slugs = (arco, capitulo) if arco and capitulo else ()
    slugs = tuple(s for s in slugs if s)

    if not slugs or not tipo:
        raise ToolRegistryError(
            "Los parámetros slugs (o arco+capitulo) y tipo son obligatorios."
        )
    if not contenido:
        raise ToolRegistryError("El contenido del artefacto no puede estar vacío.")
    validar_tamano_staging(contenido)
    for slug in slugs:
        try:
            validar_slug(slug)
        except ValueError as exc:
            raise ToolRegistryError(str(exc)) from exc

    artifact = artifact_service.crear_artefacto(
        *slugs,
        tipo=tipo,
        contenido=contenido,
    )
    preview = generar_diff_preview(proyecto, slugs, contenido)
    guardar_diff_preview(proyecto, artifact.task_id, preview)
    arguments: dict[str, Any] = {
        "slugs": list(slugs),
        "tipo": tipo,
        "descripcion": descripcion,
    }
    if len(slugs) >= 2:
        # Compatibilidad con consumidores que leen arco/capitulo.
        arguments["arco"] = slugs[0]
        arguments["capitulo"] = slugs[1]
    raise HumanConfirmationRequiredError(
        tool_name="create_artifact",
        task_id=artifact.task_id,
        preview=preview,
        arguments=arguments,
    )
