"""Ejecución de la herramienta `audit`."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from herramientas import paths as paths_mod
from herramientas.services.artifact_service import versiones_texto
from herramientas.services.models import ValidationResult
from herramientas.services.tooling.errors import ToolRegistryError
from herramientas.utils.validation import validar_slug


async def tool_audit(
    proyecto: str,
    *slugs: str,
    contenido: str | None = None,
) -> dict[str, Any]:
    """Audita un nivel hoja y devuelve un dict estructurado con fallos.

    Args:
        proyecto: Slug del proyecto.
        *slugs: Slugs de los niveles estructurales desde la raíz hasta la hoja.
        contenido: Texto del borrador en staging a auditar. Si se indica, la
            validación se limita al nivel y a ese contenido (sin revalidar la
            estructura global del proyecto ni el estado previo en disco).
            Si es None, se mantiene el comportamiento histórico sobre disco.

    Returns:
        Dict con 'valido', 'estado' y 'fallos'.
    """
    if not proyecto:
        raise ToolRegistryError("El parámetro 'proyecto' es obligatorio.")
    if not slugs:
        raise ToolRegistryError("Debe indicarse al menos un slug de nivel.")
    try:
        validar_slug(proyecto, "proyecto")
        for slug in slugs:
            validar_slug(slug)
    except ValueError as exc:
        raise ToolRegistryError(str(exc)) from exc

    def _validar() -> ValidationResult:
        from herramientas.validadores import ValidadorMorgenstern

        validador = ValidadorMorgenstern()
        if contenido is not None:
            resultado = validador.validar_nivel(
                proyecto,
                *slugs,
                contenido=contenido,
                incluir_estructura=False,
            )
        else:
            # Camino legacy intacto: validación sobre disco + estructura global.
            resultado = validador.validar_nivel(proyecto, *slugs)
        assert isinstance(resultado, ValidationResult)
        return resultado

    def _estado() -> dict[str, Any]:
        ruta_hoja = paths_mod.ruta_nivel_hoja(proyecto, *slugs)
        ruta_checkpoints = paths_mod.ruta_checkpoints(proyecto)
        suffix = "_".join(slugs)
        checkpoint = ruta_checkpoints / f"{suffix}.json"
        data: dict[str, Any] = {
            "existe": ruta_hoja.exists(),
            "versiones": [],
            "checkpoint": None,
        }
        if ruta_hoja.exists():
            # Orden descendente por número de versión (tolerante a legacy ns).
            data["versiones"] = [v.name for v in reversed(versiones_texto(ruta_hoja))]
        if checkpoint.exists():
            try:
                data["checkpoint"] = json.loads(checkpoint.read_text(encoding="utf-8"))
            except Exception as exc:
                data["checkpoint_error"] = str(exc)
        return data

    resultado = await asyncio.to_thread(_validar)
    estado = await asyncio.to_thread(_estado)
    return {
        "valido": resultado.ok,
        "estado": estado,
        "fallos": resultado.fallos,
    }
