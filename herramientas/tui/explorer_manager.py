"""Gestión del explorador de proyectos para la TUI de MORGENSTERN.

Separa la lógica de navegación de árbol de :class:`MorgensternTUI`.
"""

from __future__ import annotations

from typing import Any

from textual.widgets._tree import TreeNode

from herramientas.tui.widgets.explorer_panel import ExplorerPanel


class ExplorerManager:
    """Responsable de cargar y recorrer el árbol de proyectos.

    Args:
        app: Instancia de :class:`MorgensternTUI`.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    def _cargar_explorador(self) -> None:
        """Recarga el panel explorador con los proyectos disponibles."""
        self.app.query_one("#explorador", ExplorerPanel).cargar()

    @staticmethod
    def _walk_tree(nodo: TreeNode) -> list[TreeNode]:
        """Recorre todos los nodos del árbol de forma recursiva."""
        resultado = [nodo]
        for hijo in nodo.children:
            resultado.extend(ExplorerManager._walk_tree(hijo))
        return resultado
