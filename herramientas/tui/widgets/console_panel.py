"""Panel de consola y progreso de la TUI."""

from __future__ import annotations

from typing import Any

from textual.containers import Vertical
from textual.widgets import ProgressBar, RichLog


class ConsolePanel(Vertical):
    """Muestra logs de comandos, salidas de pipelines y barra de progreso."""

    def compose(self) -> Any:
        yield RichLog(id="consola", wrap=True, markup=True)
        yield ProgressBar(id="progress-bar", total=100)

    def escribir(self, mensaje: str) -> None:
        """Escribe un mensaje en el log de consola."""
        self.query_one("#consola", RichLog).write(mensaje)

    def mostrar_progreso(self, visible: bool) -> None:
        """Muestra u oculta la barra de progreso."""
        barra = self.query_one("#progress-bar", ProgressBar)
        if visible:
            barra.styles.visibility = "visible"
            barra.update(progress=0)
        else:
            barra.styles.visibility = "hidden"
            barra.update(progress=100)


__all__ = ["ConsolePanel"]
