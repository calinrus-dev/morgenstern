"""Esquemas internos de herramientas de creación estructural y administración."""

from __future__ import annotations

from typing import Any


def herramientas_extra() -> list[dict[str, Any]]:
    """Devuelve el esquema de herramientas de gestión de proyecto."""
    return [
        {
            "nombre": "init_project",
            "descripcion": (
                "Crea un nuevo proyecto/IP desde cero. Requiere confirmación humana "
                "antes de tocar el sistema de archivos."
            ),
            "parametros": {
                "slug": {
                    "tipo": "string",
                    "descripcion": "Slug identificador del proyecto, p. ej. 'mi_obra'.",
                },
                "nombre": {
                    "tipo": "string",
                    "descripcion": "Título legible de la obra (opcional).",
                },
                "tipo_obra": {
                    "tipo": "string",
                    "descripcion": (
                        "Tipo de obra: novela, saga, manual_tecnico, ensayo, "
                        "divulgacion, libro_psicologia, libro_economia (default: novela)."
                    ),
                },
                "esquema": {
                    "tipo": "string",
                    "descripcion": (
                        "Slug del esquema estructural; si no se indica, se usa tipo_obra."
                    ),
                },
                "genero": {
                    "tipo": "string",
                    "descripcion": "Género literario (default: fantasia).",
                },
                "subgenero": {
                    "tipo": "string",
                    "descripcion": "Subgénero opcional.",
                },
                "tono": {
                    "tipo": "string",
                    "descripcion": "Tono narrativo (default: oscuro).",
                },
                "estilo": {
                    "tipo": "string",
                    "descripcion": "Estilo narrativo (default: tercera_persona_cercana).",
                },
                "pov": {
                    "tipo": "string",
                    "descripcion": "Punto de vista (default: tercera_persona).",
                },
                "voz": {
                    "tipo": "string",
                    "descripcion": "Voz del libro; si no se indica, se usa estilo.",
                },
                "narrador": {
                    "tipo": "string",
                    "descripcion": "Narrador / POV legible; si no se indica, se usa pov.",
                },
                "publico": {
                    "tipo": "string",
                    "descripcion": "Público objetivo (default: adulto_joven).",
                },
                "longitud": {
                    "tipo": "string",
                    "descripcion": "Longitud de la obra (default: novela_estandar).",
                },
                "objetivo": {
                    "tipo": "string",
                    "descripcion": "Objetivo o propósito del libro (opcional).",
                },
            },
            "required": ["slug"],
        },
        {
            "nombre": "create_container",
            "descripcion": (
                "Crea un contenedor estructural genérico (tomo, parte, arco, "
                "capítulo, sección...) dentro del proyecto activo según su esquema. "
                "Requiere confirmación humana."
            ),
            "parametros": {
                "tipo": {
                    "tipo": "string",
                    "descripcion": (
                        "Tipo de contenedor a crear: tomo, parte, arco, capitulo, seccion."
                    ),
                },
                "slug": {
                    "tipo": "string",
                    "descripcion": "Slug del contenedor, p. ej. 'introduccion'.",
                },
                "titulo": {
                    "tipo": "string",
                    "descripcion": "Título legible del contenedor.",
                },
                "ruta_padre": {
                    "tipo": "array",
                    "descripcion": (
                        "Lista de slugs de los niveles padre, p. ej. "
                        "['001_parte', '001_capitulo'] para crear una sección."
                    ),
                },
            },
            "required": ["tipo", "slug", "titulo"],
        },
        {
            "nombre": "update_system_prompt",
            "descripcion": (
                "Actualiza el system prompt del agente para el proyecto activo. "
                "Requiere confirmación humana."
            ),
            "parametros": {
                "contenido": {
                    "tipo": "string",
                    "descripcion": "Nuevo contenido Markdown del system prompt.",
                },
            },
            "required": ["contenido"],
        },
        {
            "nombre": "status",
            "descripcion": (
                "Devuelve un resumen del estado actual del proyecto activo: "
                "tipo de obra, niveles creados y borradores pendientes."
            ),
            "parametros": {},
            "required": [],
        },
        {
            "nombre": "create_arc",
            "descripcion": (
                "Crea un nuevo arco narrativo dentro del proyecto activo. "
                "Requiere confirmación humana."
            ),
            "parametros": {
                "slug": {
                    "tipo": "string",
                    "descripcion": "Slug del arco, p. ej. 'genesis'.",
                },
                "titulo": {
                    "tipo": "string",
                    "descripcion": "Título legible del arco.",
                },
                "tipo_arco": {
                    "tipo": "string",
                    "descripcion": "Tipo de arco: desarrollo, setup, climax, etc.",
                },
            },
            "required": ["slug", "titulo"],
        },
        {
            "nombre": "create_chapter",
            "descripcion": (
                "Crea un nuevo capítulo dentro de un arco del proyecto activo. "
                "Requiere confirmación humana."
            ),
            "parametros": {
                "arco": {
                    "tipo": "string",
                    "descripcion": "Slug del arco padre, p. ej. '001_genesis'.",
                },
                "slug": {
                    "tipo": "string",
                    "descripcion": "Slug del capítulo, p. ej. 'despertar'.",
                },
                "titulo": {
                    "tipo": "string",
                    "descripcion": "Título legible del capítulo.",
                },
                "beat": {
                    "tipo": "string",
                    "descripcion": "Beat narrativo (default: desarrollo).",
                },
                "tension": {
                    "tipo": "integer",
                    "descripcion": "Nivel de tensión del 1 al 10 (default: 5).",
                },
                "emocion": {
                    "tipo": "string",
                    "descripcion": "Emoción dominante (default: inquietud).",
                },
            },
            "required": ["arco", "slug", "titulo"],
        },
        {
            "nombre": "create_character",
            "descripcion": (
                "Crea una ficha de personaje modular dentro del proyecto activo. "
                "Requiere confirmación humana."
            ),
            "parametros": {
                "nombre": {
                    "tipo": "string",
                    "descripcion": "Nombre completo del personaje.",
                },
                "rol": {
                    "tipo": "string",
                    "descripcion": "Rol: protagonista, secundario, antagonista, etc.",
                },
                "edad": {
                    "tipo": "string",
                    "descripcion": "Edad aparente/real (opcional).",
                },
                "esencia": {
                    "tipo": "string",
                    "descripcion": "Esencia del personaje (opcional).",
                },
                "otras_esencias": {
                    "tipo": "string",
                    "descripcion": "Otras esencias (opcional).",
                },
                "nivel": {
                    "tipo": "string",
                    "descripcion": "Nivel de poder/habilidad (opcional).",
                },
                "variaciones": {
                    "tipo": "string",
                    "descripcion": "Variaciones del personaje (opcional).",
                },
                "especialidad": {
                    "tipo": "string",
                    "descripcion": "Especialidad del personaje (opcional).",
                },
                "campo": {"tipo": "string", "descripcion": "Campo de acción (opcional)."},
                "aliases": {"tipo": "string", "descripcion": "Aliases (opcional)."},
            },
            "required": ["nombre"],
        },
    ]
