"""Aplicación de confirmaciones pendientes sin staging.

Centraliza el enrutado de las confirmaciones que no pasan por
``ArtifactService``: creación de arcos, capítulos, niveles, personajes,
contenedores genéricos y actualización del system prompt del proyecto.
Lo comparten el CLI conversacional (``/accept``/``/deny``) y el bucle del
agente (``resume_after_confirmation``).
"""

from __future__ import annotations

from typing import Any

from herramientas.paths import ruta_system_prompt
from herramientas.services.structure_service import StructureService

STRUCTURE_TOOLS = {"create_arc", "create_chapter", "create_level", "create_character"}

# Herramientas cuyas confirmaciones se aplican directamente, sin staging.
NO_STAGING_TOOLS = STRUCTURE_TOOLS | {"create_container", "update_system_prompt"}


def es_confirmacion_sin_staging(tool_name: str) -> bool:
    """Indica si la herramienta se aplica directamente (sin ArtifactService)."""
    return tool_name in NO_STAGING_TOOLS


def aplicar_confirmacion_estructural(
    proyecto: str, tool_name: str, arguments: dict[str, Any]
) -> str:
    """Aplica una confirmación estructural y devuelve el mensaje de éxito."""
    args = arguments
    structure = StructureService(proyecto)
    if tool_name == "create_arc":
        structure.create_arc(
            proyecto=proyecto,
            slug=str(args["slug"]),
            titulo=args.get("titulo"),
            tipo_arco=str(args.get("tipo_arco", "desarrollo")),
        )
        return f"Arco creado: {args['slug']}"
    if tool_name == "create_chapter":
        structure.create_chapter(
            proyecto=proyecto,
            arco=str(args["arco"]),
            slug=str(args["slug"]),
            titulo=args.get("titulo"),
            beat=str(args.get("beat", "desarrollo")),
            tension=int(args.get("tension", 5)),
            emocion=str(args.get("emocion", "inquietud")),
        )
        return f"Capítulo creado: {args['arco']}/{args['slug']}"
    if tool_name in ("create_level", "create_container"):
        clave_padres = "padres" if tool_name == "create_level" else "ruta_padre"
        padres = [str(p) for p in args.get(clave_padres, [])]
        structure.create_level(
            proyecto, *padres, slug=str(args["slug"]), titulo=args.get("titulo")
        )
        etiqueta = "Nivel" if tool_name == "create_level" else "Contenedor"
        return f"{etiqueta} creado: {'/'.join([*padres, str(args['slug'])])}"
    if tool_name == "create_character":
        structure.create_character(
            proyecto=proyecto,
            nombre=str(args["nombre"]),
            rol=str(args.get("rol", "secundario")),
        )
        return f"Personaje creado: {args['nombre']}"
    if tool_name == "update_system_prompt":
        ruta = ruta_system_prompt(proyecto)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(str(args["contenido"]), encoding="utf-8")
        return f"System prompt actualizado: {ruta}"
    raise ValueError(f"Herramienta de creación desconocida: {tool_name}")
