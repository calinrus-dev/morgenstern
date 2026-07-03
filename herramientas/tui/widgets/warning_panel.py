"""Panel lateral de advertencias canónicas y de auditoría."""

from __future__ import annotations

from typing import Any

from textual.containers import Vertical
from textual.widgets import Label, ListItem, ListView, Static


class WarningPanel(Vertical):
    """Lista interactiva de fallos de canon y auditoría."""

    def compose(self) -> Any:
        yield Static("⚠️ Advertencias", id="warning-title")
        yield ListView(id="warning-list")

    def actualizar(self, advertencias: list[str]) -> None:
        """Refresca la lista de advertencias."""
        lista = self.query_one("#warning-list", ListView)
        lista.clear()
        if not advertencias:
            lista.append(ListItem(Label("Sin advertencias activas")))
            return
        for adv in advertencias:
            lista.append(ListItem(Label(adv)))
