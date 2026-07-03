"""Datos asociados a un nodo del explorador de proyectos."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class NodeData:
    """Metadatos de un nodo del árbol de proyectos."""

    tipo: str  # proyecto | arco | capitulo | version | personaje | archivo | ...
    ruta: Path | None = None
    proyecto: str | None = None
    arco: str | None = None
    capitulo: str | None = None
