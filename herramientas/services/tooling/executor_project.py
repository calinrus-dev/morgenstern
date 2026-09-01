"""Ejecución de herramientas de creación y gestión estructural."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from herramientas import paths as paths_mod
from herramientas.services.models import HumanConfirmationRequiredError
from herramientas.services.structure_service import StructureService
from herramientas.services.tooling.errors import ToolRegistryError


async def tool_init_project(
    slug: str,
    structure_service: StructureService,
    nombre: str | None = None,
    genero: str = "fantasia",
    subgenero: str = "",
    tono: str = "oscuro",
    estilo: str = "tercera_persona_cercana",
    pov: str = "tercera_persona",
    publico: str = "adulto_joven",
    longitud: str = "novela_estandar",
    tipo_obra: str = "novela",
    esquema: str | None = None,
    objetivo: str = "",
    voz: str = "",
    narrador: str = "",
) -> str:
    """Preview de creación de proyecto; requiere confirmación."""
    if not slug:
        raise ToolRegistryError("El parámetro 'slug' es obligatorio.")
    preview = structure_service.preview_init_project(
        slug=slug,
        nombre=nombre,
        genero=genero,
        subgenero=subgenero,
        tono=tono,
        estilo=estilo,
        pov=pov,
        voz=voz,
        narrador=narrador,
        publico=publico,
        longitud=longitud,
        tipo_obra=tipo_obra,
        esquema=esquema,
        objetivo=objetivo,
    )
    raise HumanConfirmationRequiredError(
        tool_name="init_project",
        task_id=slug,
        preview=preview,
        arguments={
            "slug": slug,
            "nombre": nombre,
            "tipo_obra": tipo_obra,
            "esquema": esquema,
            "genero": genero,
            "subgenero": subgenero,
            "tono": tono,
            "estilo": estilo,
            "pov": pov,
            "voz": voz,
            "narrador": narrador,
            "publico": publico,
            "longitud": longitud,
            "objetivo": objetivo,
        },
    )


async def tool_create_container(
    proyecto: str,
    tipo: str,
    slug: str,
    titulo: str,
    ruta_padre: list[str] | None = None,
) -> str:
    """Preview de creación de contenedor estructural genérico."""
    if not tipo or not slug or not titulo:
        raise ToolRegistryError(
            "Los parámetros 'tipo', 'slug' y 'titulo' son obligatorios."
        )
    from herramientas import bricks

    try:
        ruta = bricks.preview_crear_nivel(
            proyecto,
            *(ruta_padre or []),
            slug=slug,
            titulo=titulo,
        )
    except Exception as exc:
        raise ToolRegistryError(
            f"No se pudo calcular el preview del contenedor: {exc}"
        ) from exc

    preview = (
        f"Se va a crear un contenedor de tipo '{tipo}':\n"
        f"  Slug: {slug}\n"
        f"  Título: {titulo}\n"
        f"  Ruta padre: {'/'.join(ruta_padre or []) or '(raíz)'}\n"
        f"  Ruta destino: {ruta}\n"
    )
    raise HumanConfirmationRequiredError(
        tool_name="create_container",
        task_id=f"{proyecto}/{tipo}/{slug}",
        preview=preview,
        arguments={
            "tipo": tipo,
            "slug": slug,
            "titulo": titulo,
            "ruta_padre": ruta_padre or [],
        },
    )


async def tool_update_system_prompt(proyecto: str, contenido: str) -> str:
    """Preview de actualización del system prompt del proyecto."""
    if not contenido:
        raise ToolRegistryError("El contenido no puede estar vacío.")
    ruta = paths_mod.ruta_system_prompt(proyecto)
    preview = (
        f"Se va a actualizar el system prompt del proyecto '{proyecto}':\n"
        f"  Ruta: {ruta}\n"
        f"  Caracteres: {len(contenido)}\n"
    )
    raise HumanConfirmationRequiredError(
        tool_name="update_system_prompt",
        task_id=f"{proyecto}/system_prompt",
        preview=preview,
        arguments={"contenido": contenido},
    )


def tool_status(proyecto: str, ruta_proyecto: Path) -> str:
    """Resumen del estado del proyecto activo."""
    from herramientas.services.work_schema import cargar_esquema_proyecto

    schema = cargar_esquema_proyecto(
        proyecto, root_dir=ruta_proyecto.parent.parent
    )
    ruta_raiz = ruta_proyecto / schema.nivel_raiz().plural
    contenedores = sorted(ruta_raiz.iterdir()) if ruta_raiz.exists() else []
    lineas = [
        f"Proyecto: {proyecto}",
        f"Esquema: {schema.etiqueta} ({schema.slug})",
        f"Dominio: {schema.dominio}",
        f"Niveles: {' > '.join(n.slug for n in schema.niveles)}",
        f"Contenedores raíz ({schema.nivel_raiz().plural}): {len(contenedores)}",
    ]
    for c in contenedores:
        lineas.append(f"  - {c.name}")
    return "\n".join(lineas)


async def tool_create_arc(
    proyecto: str,
    structure_service: StructureService,
    slug: str,
    titulo: str,
    tipo_arco: str = "desarrollo",
) -> str:
    """Preview de creación de arco; requiere confirmación."""
    if not slug or not titulo:
        raise ToolRegistryError("Los parámetros 'slug' y 'titulo' son obligatorios.")
    preview = structure_service.preview_create_arc(
        proyecto=proyecto,
        slug=slug,
        titulo=titulo,
        tipo_arco=tipo_arco,
    )
    raise HumanConfirmationRequiredError(
        tool_name="create_arc",
        task_id=f"{proyecto}/arco/{slug}",
        preview=preview,
        arguments={
            "slug": slug,
            "titulo": titulo,
            "tipo_arco": tipo_arco,
        },
    )


async def tool_create_chapter(
    proyecto: str,
    structure_service: StructureService,
    arco: str,
    slug: str,
    titulo: str,
    beat: str = "desarrollo",
    tension: int = 5,
    emocion: str = "inquietud",
) -> str:
    """Preview de creación de capítulo; requiere confirmación."""
    if not arco or not slug or not titulo:
        raise ToolRegistryError(
            "Los parámetros 'arco', 'slug' y 'titulo' son obligatorios."
        )
    preview = structure_service.preview_create_chapter(
        proyecto=proyecto,
        arco=arco,
        slug=slug,
        titulo=titulo,
        beat=beat,
        tension=tension,
        emocion=emocion,
    )
    raise HumanConfirmationRequiredError(
        tool_name="create_chapter",
        task_id=f"{proyecto}/{arco}/cap/{slug}",
        preview=preview,
        arguments={
            "arco": arco,
            "slug": slug,
            "titulo": titulo,
            "beat": beat,
            "tension": tension,
            "emocion": emocion,
        },
    )


async def tool_create_character(
    proyecto: str,
    structure_service: StructureService,
    nombre: str,
    rol: str = "secundario",
    **datos: Any,
) -> str:
    """Preview de creación de personaje; requiere confirmación."""
    if not nombre:
        raise ToolRegistryError("El parámetro 'nombre' es obligatorio.")
    preview = structure_service.preview_create_character(
        proyecto=proyecto,
        nombre=nombre,
        rol=rol,
        **datos,
    )
    raise HumanConfirmationRequiredError(
        tool_name="create_character",
        task_id=f"{proyecto}/pj/{nombre}",
        preview=preview,
        arguments={"nombre": nombre, "rol": rol, **datos},
    )
