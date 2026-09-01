"""Shim de compatibilidad legacy.

Los casos de uso del CLI viven en ``herramientas.services.use_cases``
(ubicación neutra, desacoplada de la UI). Este módulo solo reexporta los
símbolos para que el código y los tests legacy que importan desde
``herramientas.cli_app.use_cases`` sigan funcionando.

Código nuevo debe importar desde ``herramientas.services.use_cases``.
"""

from herramientas.services.application_service import ApplicationService
from herramientas.services.artifact_service import ArtifactService
from herramientas.services.autopilot_worker import AutopilotHaltedError, AutopilotWorker
from herramientas.services.models import Artifact, Task, ValidationResult
from herramientas.services.session_state import MorgenSession
from herramientas.services.tooling import ToolRegistry
from herramientas.services.use_cases import (
    LogCallback,
    PhaseCallback,
    ResultCallback,
    Spinner,
    SpinnerFactory,
    UseCaseCallbacks,
    _extraer_scope,
    _extraer_slugs,
    _tarea_con_progreso,
    auditar_capitulo,
    compilar_proyecto,
    ejecutar_autopilot,
    ejecutar_autopilot_plan,
    exportar_arco,
    exportar_capitulo,
    exportar_entregables,
    exportar_obra,
    inyectar_cambios,
    redactar_capitulo,
    renderizar_audio,
    renderizar_video,
    validar_capitulo,
)

__all__ = [
    "ApplicationService",
    "Artifact",
    "ArtifactService",
    "AutopilotHaltedError",
    "AutopilotWorker",
    "LogCallback",
    "MorgenSession",
    "PhaseCallback",
    "ResultCallback",
    "Spinner",
    "SpinnerFactory",
    "Task",
    "ToolRegistry",
    "UseCaseCallbacks",
    "ValidationResult",
    "_extraer_scope",
    "_extraer_slugs",
    "_tarea_con_progreso",
    "auditar_capitulo",
    "compilar_proyecto",
    "ejecutar_autopilot",
    "ejecutar_autopilot_plan",
    "exportar_arco",
    "exportar_capitulo",
    "exportar_entregables",
    "exportar_obra",
    "inyectar_cambios",
    "redactar_capitulo",
    "renderizar_audio",
    "renderizar_video",
    "validar_capitulo",
]
