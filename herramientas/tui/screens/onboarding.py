"""Pantalla de onboarding para usuarios sin proyectos."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static


class OnboardingScreen(ModalScreen[None]):
    """Pantalla de bienvenida cuando no existen proyectos."""

    DEFAULT_CSS = """
    OnboardingScreen {
        align: center middle;
    }
    #onboarding-box {
        width: 70;
        height: auto;
        border: thick $background 80%;
        background: $surface;
        padding: 1 2;
    }
    #onboarding-title {
        text-style: bold;
        color: $accent;
        text-align: center;
        width: 100%;
        margin-bottom: 1;
    }
    #onboarding-text {
        color: $text;
        margin-bottom: 1;
    }
    #onboarding-buttons {
        height: auto;
        align: center middle;
    }
    Button {
        margin: 0 1;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical(id="onboarding-box"):
            yield Static("✦ MORGENSTERN v13.0 ✦", id="onboarding-title")
            yield Static(
                "Bienvenido a la factoría literaria. "
                "No tienes proyectos todavía. Crea uno para empezar a escribir, "
                "auditar y compilar tu IP.",
                id="onboarding-text",
            )
            with Horizontal(id="onboarding-buttons"):
                yield Button("➕ Nuevo proyecto", id="btn-nuevo", variant="primary")
                yield Button("📖 Crear demo", id="btn-demo", variant="success")
                yield Button("Cerrar", id="btn-cerrar")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        from herramientas.tui.app import MorgensternTUI

        app = self.app
        if not isinstance(app, MorgensternTUI):
            self.dismiss()
            return
        if event.button.id == "btn-nuevo":
            app.call_later(app._focus_command_with_text, "/init ")
        elif event.button.id == "btn-demo":
            app.call_later(app._crear_proyecto_demo)
        self.dismiss()
