"""Paquete de la jaula semántica de herramientas del agente MORGENSTERN.

Expone `ToolRegistry` como fachada estable. La implementación interna está
dividida por responsabilidades en submódulos.
"""

from __future__ import annotations

from herramientas.services.tooling.errors import (
    ToolRegistryError,
    ToolSecurityError,
)
from herramientas.services.tooling.registry import ToolRegistry

__all__ = [
    "ToolRegistry",
    "ToolRegistryError",
    "ToolSecurityError",
]
