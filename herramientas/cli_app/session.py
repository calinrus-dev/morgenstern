"""Shim de compatibilidad legacy.

La implementación del estado de sesión vive en
``herramientas.services.session_state`` (ubicación neutra, desacoplada de la
UI). Este módulo solo reexporta los símbolos para que el código y los tests
legacy que importan desde ``herramientas.cli_app.session`` sigan funcionando.

Código nuevo debe importar desde ``herramientas.services.session_state``.
"""

from herramientas import paths as paths_mod
from herramientas.providers import LLMClient, crear_cliente_llm
from herramientas.services.context_shield import ContextShield
from herramientas.services.git_checkpoint import GitCheckpointError, GitCheckpointService
from herramientas.services.session_state import Message, MorgenSession
from herramientas.services.state_machine import FlightMode, StateMachine
from herramientas.services.task_registry import TaskRegistry
from herramientas.services.work_schema import cargar_esquema_proyecto

__all__ = [
    "ContextShield",
    "FlightMode",
    "GitCheckpointError",
    "GitCheckpointService",
    "LLMClient",
    "Message",
    "MorgenSession",
    "StateMachine",
    "TaskRegistry",
    "cargar_esquema_proyecto",
    "crear_cliente_llm",
    "paths_mod",
]
