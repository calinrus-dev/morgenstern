"""
Helpers legacy para herramientas invocables por el agente de la TUI.

La implementación real vive en herramientas.services.tool_registry y
herramientas.services.agent_loop. Este módulo se mantiene como fachada
estable para posibles consumidores externos.
"""

from __future__ import annotations

from typing import Any

from herramientas.services import TaskRegistry, ToolRegistry


def renderizar_esquema_herramientas() -> str:
    """Devuelve el esquema de herramientas usando la jaula semántica real."""
    registry = ToolRegistry(proyecto="demo", task_registry=TaskRegistry())
    return registry.renderizar_esquema()


def ejecutar_llamada_herramienta(llamada: dict[str, Any]) -> str:
    """Ejecuta una llamada a herramienta de forma síncrona (wrapper legacy)."""
    registry = ToolRegistry(proyecto="demo", task_registry=TaskRegistry())
    import asyncio

    resultado = asyncio.run(
        registry.execute(
            llamada.get("nombre", ""),
            llamada.get("argumentos", {}),
        )
    )
    if not resultado.get("ok"):
        return f"Error: {resultado.get('error', 'desconocido')}"
    res = resultado.get("resultado")
    if isinstance(res, str):
        return res
    import json

    return json.dumps(res, ensure_ascii=False, indent=2)
