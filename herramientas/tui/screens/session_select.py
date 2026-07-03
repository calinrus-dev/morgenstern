"""Pantalla modal interactiva para la gestión y selección de sesiones de chat."""

from __future__ import annotations

from typing import Any

from textual import on
from textual.app import ComposeResult
from textual.containers import Grid, Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, OptionList
from textual.widgets.option_list import Option


class SessionSelectScreen(ModalScreen[str | None]):
    """Pantalla modal para listar, cargar, crear y borrar sesiones de chat."""

    BINDINGS = [
        ("escape", "dismiss(None)", "Cerrar"),
        ("n", "toggle_input", "Nueva sesión"),
        ("d", "borrar_seleccionada", "Borrar sesión"),
    ]

    CSS = """
    SessionSelectScreen {
        align: center middle;
        background: rgba(0, 0, 0, 0.65);
    }

    #session-grid {
        width: 80;
        height: 25;
        border: double $accent;
        background: $surface;
    }

    #session-container {
        padding: 1 2;
    }

    #session-title {
        font: bold;
        width: 100%;
        content-align: center middle;
        margin-bottom: 1;
        color: $accent;
    }

    #session-help {
        width: 100%;
        content-align: center middle;
        margin-bottom: 1;
        color: $text-muted;
        font-size: 85%;
    }

    #session-list {
        height: 1fr;
        border: tall $primary-background;
    }

    #new-session-bar {
        height: auto;
        margin-top: 1;
        align: middle;
    }

    #new-session-input {
        width: 1fr;
    }

    #new-session-bar Button {
        margin-left: 1;
        min-width: 8;
    }

    .hidden {
        display: none;
    }
    """

    def __init__(self, app_instance: Any, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.tui_app = app_instance
        self.sesiones: list[str] = []

    def compose(self) -> ComposeResult:
        with Grid(id="session-grid"), Vertical(id="session-container"):
            yield Label("💬 Gestión de Sesiones de Chat", id="session-title")
            yield Label(
                "Subir/Bajar. [Enter] Cargar. [N] Nueva sesión. [D] Borrar. [Esc] Salir.",
                id="session-help",
            )
            yield OptionList(id="session-list")
            with Horizontal(id="new-session-bar", classes="hidden"):
                yield Input(placeholder="Nombre de la nueva sesión...", id="new-session-input")
                yield Button("Crear", id="btn-crear-session", variant="success")
                yield Button("Cancelar", id="btn-cancelar-session", variant="error")

    def on_mount(self) -> None:
        self.cargar_sesiones()

    def cargar_sesiones(self) -> None:
        """Busca las sesiones de chat persistidas en disco para el capítulo activo."""
        option_list = self.query_one("#session-list", OptionList)
        option_list.clear_options()

        ruta_default = self.tui_app.chat_manager._ruta_chat_persistente("default")
        ruta_dummy = self.tui_app.chat_manager._ruta_chat_persistente("dummy")

        self.sesiones = []
        if ruta_default and ruta_default.exists():
            self.sesiones.append("default")

        if ruta_dummy:
            ruta_dir = ruta_dummy.parent
            if ruta_dir.exists():
                for p in sorted(ruta_dir.glob("*.json")):
                    if p.stem not in {"default", "dummy"}:
                        self.sesiones.append(p.stem)

        for s in self.sesiones:
            option_list.add_option(Option(s, id=s))

        # Enfocar la lista
        option_list.focus()

    @on(OptionList.OptionSelected)
    def seleccionar_sesion(self, event: OptionList.OptionSelected) -> None:
        """Carga la sesión seleccionada al pulsar Enter o hacer doble clic."""
        if event.option and event.option.id:
            self.dismiss(event.option.id)

    def action_toggle_input(self) -> None:
        """Muestra u oculta la barra de creación de nueva sesión."""
        bar = self.query_one("#new-session-bar", Horizontal)
        inp = self.query_one("#new-session-input", Input)
        if "hidden" in bar.classes:
            bar.remove_class("hidden")
            inp.focus()
        else:
            bar.add_class("hidden")
            self.query_one("#session-list", OptionList).focus()

    def action_borrar_seleccionada(self) -> None:
        """Borra la sesión seleccionada actualmente."""
        option_list = self.query_one("#session-list", OptionList)
        if option_list.highlighted is None:
            return
        opt = option_list.get_option_at_index(option_list.highlighted)
        if not opt or not opt.id:
            return
        nombre = opt.id
        if nombre == "default":
            self.tui_app.notify(
                "No se puede borrar la sesión default.",
                title="Sesiones",
                severity="warning",
            )
            return

        self.tui_app.chat_manager._chat_borrar([nombre])
        self.cargar_sesiones()

    @on(Button.Pressed, "#btn-crear-session")
    @on(Input.Submitted, "#new-session-input")
    def crear_nueva_sesion(self) -> None:
        """Crea una nueva sesión de chat con el nombre ingresado."""
        inp = self.query_one("#new-session-input", Input)
        nombre = inp.value.strip()
        if not nombre:
            self.tui_app.notify(
                "Escribe un nombre de sesión válido.",
                title="Sesiones",
                severity="warning",
            )
            return

        self.tui_app.chat_manager._chat_nuevo([nombre])
        inp.value = ""
        self.action_toggle_input()
        self.cargar_sesiones()

    @on(Button.Pressed, "#btn-cancelar-session")
    def cancelar_creacion(self) -> None:
        """Cancela la creación y vuelve al listado."""
        self.action_toggle_input()
