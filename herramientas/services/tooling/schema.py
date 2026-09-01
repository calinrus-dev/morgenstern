"""Definición consolidada del esquema interno de herramientas."""

from __future__ import annotations

from typing import Any

from herramientas.services.tooling.schema_core import herramientas_core
from herramientas.services.tooling.schema_extra import herramientas_extra


def schema_interno() -> list[dict[str, Any]]:
    """Devuelve la lista completa de esquemas de herramientas."""
    return herramientas_core() + herramientas_extra()
