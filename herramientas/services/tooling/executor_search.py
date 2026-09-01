"""Ejecución de la herramienta `search_lore`."""

from __future__ import annotations

from typing import Any

from herramientas.services.tooling.errors import ToolRegistryError


async def tool_search_lore(proyecto: str, consulta: str, top_k: int) -> list[dict[str, Any]]:
    """Recupera fragmentos relevantes del lore usando TF-IDF + embeddings.

    Args:
        proyecto: Slug del proyecto activo.
        consulta: Pregunta o tema de búsqueda.
        top_k: Número máximo de fragmentos a devolver.

    Returns:
        Lista de resultados con ruta, título, score y fragmento truncado.
    """
    if not consulta:
        raise ToolRegistryError("El parámetro 'consulta' es obligatorio.")
    from herramientas.services.context_retriever import ContextRetriever

    recuperador = ContextRetriever(proyecto)
    resultados = await recuperador.recuperar(consulta, top_k=top_k)
    return [
        {
            "ruta": r.ruta,
            "titulo": r.titulo,
            "score": r.score,
            "fragmento": r.fragmento[:300],
        }
        for r in resultados
    ]
