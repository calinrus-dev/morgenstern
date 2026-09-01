"""Fachada pública del registro de herramientas del agente."""

from __future__ import annotations

from typing import Any, Protocol

from herramientas import paths as paths_mod
from herramientas.services.artifact_service import ArtifactService
from herramientas.services.structure_service import StructureService
from herramientas.services.task_registry import TaskRegistry
from herramientas.services.tooling.executor import ToolExecutor
from herramientas.services.tooling.formatters import (
    obtener_esquema_herramientas_anthropic,
    obtener_esquema_herramientas_openai,
)
from herramientas.services.tooling.schema import schema_interno
from herramientas.services.tooling.security import (
    MAX_READ_BYTES,
    MAX_STAGING_BYTES,
    PROHIBITED_SUFFIXES,
)


class ToolRegistry(ToolExecutor):
    """Registro y ejecutor de las palancas semánticas del agente.

    Conserva la API pública histórica: atributos de seguridad, `schema()`,
    `execute()`, formatos OpenAI/Anthropic y `renderizar_esquema()`.
    La implementación concreta vive en submódulos especializados.
    """

    MAX_READ_BYTES = MAX_READ_BYTES
    MAX_STAGING_BYTES = MAX_STAGING_BYTES
    PROHIBITED_SUFFIXES = PROHIBITED_SUFFIXES

    def __init__(
        self,
        proyecto: str,
        task_registry: TaskRegistry,
        artifact_service: ArtifactService | None = None,
        structure_service: StructureService | None = None,
    ) -> None:
        super().__init__(
            proyecto=proyecto,
            task_registry=task_registry,
            artifact_service=artifact_service or ArtifactService(proyecto),
            structure_service=structure_service or StructureService(),
            ruta_proyecto=paths_mod.ruta_proyecto(proyecto),
        )

    def schema(self) -> list[dict[str, Any]]:
        """Devuelve el esquema de herramientas para incluir en prompts."""
        return schema_interno()

    def _schema_interno(self) -> list[dict[str, Any]]:
        """Alias privado para mantener compatibilidad con callers antiguos."""
        return schema_interno()

    def obtener_esquema_herramientas_openai(self) -> list[dict[str, Any]]:
        """Devuelve las palancas semánticas en formato Function Calling OpenAI/Kimi."""
        return obtener_esquema_herramientas_openai()

    def obtener_esquema_herramientas_anthropic(self) -> list[dict[str, Any]]:
        """Devuelve las palancas semánticas en formato nativo de Anthropic."""
        return obtener_esquema_herramientas_anthropic()

    def renderizar_esquema(self) -> str:
        """Renderiza el esquema de herramientas como texto para prompts."""
        lineas = ["Herramientas disponibles (usa exactamente TOOL:{...} para invocar):"]
        for h in self.schema():
            lineas.append(f"- {h['nombre']}: {h['descripcion']}")
            for param, meta in h["parametros"].items():
                lineas.append(f"    * {param} ({meta['tipo']}): {meta['descripcion']}")
        lineas.append("")
        lineas.append("Formato de llamada:")
        lineas.append('TOOL:{"nombre": "read", "argumentos": {"ruta": "..."}}')
        lineas.append("Si no necesitas herramientas, responde directamente al usuario.")
        return "\n".join(lineas)


class ToolRegistryLike(Protocol):
    """Protocolo mínimo para registros de herramientas consumidos por AgentLoop."""

    def schema(self) -> list[dict[str, Any]]: ...

    async def execute(
        self, nombre: str, argumentos: dict[str, Any]
    ) -> dict[str, Any]: ...

    def renderizar_esquema(self) -> str: ...

    def obtener_esquema_herramientas_openai(self) -> list[dict[str, Any]]: ...

    def obtener_esquema_herramientas_anthropic(self) -> list[dict[str, Any]]: ...
