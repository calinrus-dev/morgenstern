"""Esquemas internos de las herramientas de lectura/escritura/auditoría."""

from __future__ import annotations

from typing import Any


def herramientas_core() -> list[dict[str, Any]]:
    """Devuelve el esquema de las herramientas centrales del agente."""
    return [
        {
            "nombre": "read",
            "descripcion": (
                "Lee un archivo Markdown del proyecto activo. "
                "Solo puede acceder a archivos dentro del directorio del proyecto."
            ),
            "parametros": {
                "ruta": {
                    "tipo": "string",
                    "descripcion": (
                        "Ruta relativa al proyecto, p. ej. "
                        "'arcos/acto_1/capitulos/01/texto_v001.md'."
                    ),
                }
            },
            "required": ["ruta"],
        },
        {
            "nombre": "create_artifact",
            "descripcion": (
                "Crea un nuevo borrador, auditoría o análisis en la zona de "
                "aislamiento (staging). Es la única forma de escribir contenido "
                "generado por el agente; nunca toca archivos definitivos. "
                "Requiere confirmación humana antes de aplicarse."
            ),
            "parametros": {
                "slugs": {
                    "tipo": "array",
                    "descripcion": (
                        "Lista de slugs desde la raíz hasta la hoja, p. ej. "
                        "['001_genesis', '001_despertar'] o "
                        "['001_parte', '001_capitulo', '001_seccion']."
                    ),
                },
                "arco": {
                    "tipo": "string",
                    "descripcion": "Slug del arco (legacy; usar 'slugs').",
                },
                "capitulo": {
                    "tipo": "string",
                    "descripcion": "Slug del capítulo (legacy; usar 'slugs').",
                },
                "tipo": {
                    "tipo": "string",
                    "descripcion": (
                        "Tipo de artefacto: 'redaccion', 'auditoria', "
                        "'auditoria_formato', etc."
                    ),
                },
                "contenido": {
                    "tipo": "string",
                    "descripcion": "Contenido Markdown completo del artefacto.",
                },
                "descripcion": {
                    "tipo": "string",
                    "descripcion": "Descripción corta opcional del artefacto.",
                },
            },
            "required": ["tipo", "contenido"],
        },
        {
            "nombre": "edit_staging",
            "descripcion": (
                "Modifica un artefacto existente en la zona de aislamiento (staging). "
                "Solo se usa cuando el usuario pide cambios sobre un borrador ya creado."
            ),
            "parametros": {
                "task_id": {
                    "tipo": "string",
                    "descripcion": "Identificador del artefacto en staging.",
                },
                "contenido": {
                    "tipo": "string",
                    "descripcion": "Nuevo contenido Markdown del artefacto.",
                },
            },
            "required": ["task_id", "contenido"],
        },
        {
            "nombre": "audit",
            "descripcion": (
                "Audita un nivel hoja: validación estructural + estado de versiones. "
                "Devuelve JSON con 'valido' y 'estado'."
            ),
            "parametros": {
                "proyecto": {"tipo": "string", "descripcion": "Slug del proyecto."},
                "slugs": {
                    "tipo": "array",
                    "descripcion": (
                        "Lista de slugs desde la raíz hasta la hoja, p. ej. "
                        "['001_genesis', '001_despertar'] o "
                        "['001_parte', '001_capitulo', '001_seccion']."
                    ),
                },
            },
            "required": ["proyecto", "slugs"],
        },
        {
            "nombre": "plan",
            "descripcion": (
                "Manipula el planificador de tareas. Acciones: 'agregar', "
                "'aprobar', 'rechazar', 'limpiar'."
            ),
            "parametros": {
                "accion": {
                    "tipo": "string",
                    "descripcion": "Una de: agregar, aprobar, rechazar, limpiar.",
                },
                "parametros": {
                    "tipo": "object",
                    "descripcion": "Parámetros específicos de la acción.",
                },
            },
            "required": ["accion", "parametros"],
        },
        {
            "nombre": "search_lore",
            "descripcion": (
                "Busca información relevante en el lore y documentos del proyecto "
                "mediante recuperación semántica (RAG). Úsala para verificar "
                "consistencia de nombres, reglas mágicas, cronología y hechos "
                "canónicos antes de emitir un veredicto."
            ),
            "parametros": {
                "consulta": {
                    "tipo": "string",
                    "descripcion": (
                        "Pregunta o tema sobre el que buscar contexto en el lore, "
                        "p. ej. 'reglas de la magia de sangre' o 'relación entre Vlad y María'."
                    ),
                },
                "top_k": {
                    "tipo": "integer",
                    "descripcion": (
                        "Número máximo de fragmentos relevantes a devolver (default 3)."
                    ),
                },
            },
            "required": ["consulta"],
        },
        {
            "nombre": "compile_verify",
            "descripcion": (
                "Verifica que la compilación EPUB no tenga errores de empaquetado. "
                "Si se omiten slugs, verifica la obra completa."
            ),
            "parametros": {
                "slugs": {
                    "tipo": "array",
                    "descripcion": (
                        "Filtro opcional por slugs del nivel hoja, p. ej. "
                        "['001_genesis', '001_despertar']."
                    ),
                },
            },
            "required": [],
        },
    ]
