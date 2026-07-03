"""Pantalla modal para editar el system prompt del proyecto."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static, TextArea


class SystemPromptScreen(ModalScreen[str | None]):
    """Editor de system prompt con preview y botones guardar/cancelar."""

    DEFAULT_CSS = """
    SystemPromptScreen {
        align: center middle;
    }
    #system-prompt-dialog {
        width: 80;
        height: 30;
        border: thick $background 80%;
        background: $surface;
        padding: 1 2;
    }
    #system-prompt-title {
        text-align: center;
        text-style: bold;
        color: $accent;
        height: auto;
    }
    #system-prompt-area {
        height: 1fr;
        border: solid $primary;
    }
    #system-prompt-buttons {
        height: auto;
        align: right middle;
    }
    """

    def __init__(self, ruta: Path, contenido_inicial: str, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.ruta = ruta
        self.contenido_inicial = contenido_inicial

    def compose(self) -> ComposeResult:
        with Vertical(id="system-prompt-dialog"):
            yield Static("✦ System Prompt del Agente ✦", id="system-prompt-title")
            yield TextArea(text=self.contenido_inicial, id="system-prompt-area")
            with Horizontal(id="system-prompt-buttons"):
                yield Button("Guardar", id="btn-guardar", variant="success")
                yield Button("Cancelar", id="btn-cancelar", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-guardar":
            texto = self.query_one("#system-prompt-area", TextArea).text
            self.dismiss(texto)
        else:
            self.dismiss(None)
