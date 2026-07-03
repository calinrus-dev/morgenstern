"""Widget de tarjeta de artefacto para la zona de aislamiento."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Static

from herramientas.services.models import Artifact


class ArtifactCard(Static):
    """Tarjeta interactiva que representa un artefacto en staging."""

    DEFAULT_CSS = """
    ArtifactCard {
        border: round $accent;
        background: $surface;
        padding: 1;
        margin: 1 0;
        height: auto;
    }
    .artifact-title {
        text-style: bold;
        color: $accent;
    }
    .artifact-meta {
        color: $text-muted;
        margin-bottom: 1;
    }
    .artifact-actions {
        height: auto;
    }
    ArtifactCard Button {
        margin: 0 1;
    }
    """

    def __init__(self, artifact: Artifact, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.artifact = artifact

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(self._titulo(), classes="artifact-title")
            yield Static(self._meta(), classes="artifact-meta")
            with Horizontal(classes="artifact-actions"):
                yield Button("✅ Aceptar", id="btn-aceptar", variant="success")
                yield Button("❌ Denegar", id="btn-denegar", variant="error")
                yield Button("✏️ Modificar", id="btn-modificar", variant="primary")

    def _titulo(self) -> str:
        return f"Artefacto: {self.artifact.tipo} — {self.artifact.arco}/{self.artifact.capitulo}"

    def _meta(self) -> str:
        lineas = [
            f"ID: {self.artifact.task_id}",
            (
                f"Coste: ${self.artifact.coste_usd:.4f} | "
                f"Tokens: {self.artifact.tokens_in}+{self.artifact.tokens_out}"
            ),
        ]
        if self.artifact.ruta_diff and self.artifact.ruta_diff.exists():
            lineas.append("Diff disponible")
        return "\n".join(lineas)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        from herramientas.tui.app import MorgensternTUI

        app = self.app
        if not isinstance(app, MorgensternTUI):
            return
        if event.button.id == "btn-aceptar":
            app.call_later(app._aplicar_artefacto, self.artifact.task_id)
        elif event.button.id == "btn-denegar":
            app.call_later(app._rechazar_artefacto, self.artifact.task_id)
        elif event.button.id == "btn-modificar":
            app.call_later(app._preparar_modificar_artefacto, self.artifact.task_id)
