"""Pantalla modal de configuracion inicial para la TUI de MORGENSTERN."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static

from herramientas import setup_assistant


class SetupScreen(ModalScreen[dict[str, str] | None]):
    """Modal de bienvenida que configura .env antes de arrancar la TUI."""

    DEFAULT_CSS = """
    SetupScreen {
        align: center middle;
    }
    #setup-box {
        width: 90;
        height: auto;
        max-height: 90%;
        border: thick $accent 60%;
        background: $surface;
        padding: 1 2;
    }
    #setup-title {
        text-style: bold;
        color: $accent;
        text-align: center;
        width: 100%;
        margin-bottom: 1;
    }
    #setup-subtitle {
        color: $text-muted;
        text-align: center;
        margin-bottom: 1;
    }
    #setup-form {
        height: auto;
    }
    .setup-label {
        margin: 1 0 0 0;
        color: $text;
    }
    Input {
        margin: 0 0 1 0;
    }
    RadioSet {
        margin: 0 0 1 0;
    }
    Select {
        margin: 0 0 1 0;
    }
    Checkbox {
        margin: 0 0 1 0;
    }
    #setup-buttons {
        height: auto;
        align: center middle;
        margin-top: 1;
    }
    Button {
        margin: 0 1;
    }
    #setup-error {
        color: $error;
        text-align: center;
        margin-top: 1;
    }
    """

    def __init__(self, *, root_dir: Path | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._root_dir = root_dir or Path.cwd()
        self._proveedor_seleccionado = setup_assistant.PROVEEDORES_LLM[0]
        self._notif_seleccionada = setup_assistant.PROVEEDORES_NOTIFICACION[0]

    def compose(self) -> ComposeResult:
        with Vertical(id="setup-box"):
            yield Static("✦ MORGENSTERN v13.0 ✦", id="setup-title")
            yield Static(
                "Bienvenido. Antes de empezar, configura tu entorno.",
                id="setup-subtitle",
            )
            with Vertical(id="setup-form"):
                yield Label("Proveedor principal de LLM:", classes="setup-label")
                opciones_llm = [
                    (self._etiqueta_proveedor(p), idx)
                    for idx, p in enumerate(setup_assistant.PROVEEDORES_LLM)
                ]
                yield Select(opciones_llm, value=0, id="select-llm")

                yield Label("API Key:", classes="setup-label")
                yield Input(
                    placeholder="sk-...",
                    password=True,
                    id="input-api-key",
                )

                yield Label("Directorio raiz del monorepo:", classes="setup-label")
                yield Input(
                    value=str(self._root_dir),
                    id="input-root",
                )

                yield Label("Directorio de exportacion:", classes="setup-label")
                yield Input(
                    value=str(self._root_dir / "distribucion"),
                    id="input-dist",
                )

                yield Checkbox(
                    "Activar panel de auditoria multi-agente",
                    id="check-audit",
                )

                yield Label("Notificaciones de freno de emergencia:", classes="setup-label")
                opciones_notif = [
                    (n.nombre, idx)
                    for idx, n in enumerate(setup_assistant.PROVEEDORES_NOTIFICACION)
                ]
                yield Select(opciones_notif, value=0, id="select-notif")

                with Vertical(id="notif-fields"):
                    yield Label("URL del webhook:", classes="setup-label")
                    yield Input(placeholder="https://...", id="input-notif-url")
                    yield Label("Token del bot:", classes="setup-label")
                    yield Input(placeholder="...", id="input-notif-token")
                    yield Label("Chat ID:", classes="setup-label")
                    yield Input(placeholder="...", id="input-notif-chat")

            with Horizontal(id="setup-buttons"):
                yield Button("Guardar y continuar", id="btn-guardar", variant="primary")
                yield Button("Usar modo mock", id="btn-mock", variant="success")

            yield Static("", id="setup-error")

    @staticmethod
    def _etiqueta_proveedor(proveedor: setup_assistant.ProveedorLLM) -> str:
        if proveedor.recomendado:
            return f"{proveedor.nombre} [Recomendado]"
        return proveedor.nombre

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "select-llm":
            idx = event.value if isinstance(event.value, int) else 0
            self._proveedor_seleccionado = setup_assistant.PROVEEDORES_LLM[idx]
        elif event.select.id == "select-notif":
            idx = event.value if isinstance(event.value, int) else 0
            self._notif_seleccionada = setup_assistant.PROVEEDORES_NOTIFICACION[idx]
            self._actualizar_campos_notif()

    def _actualizar_campos_notif(self) -> None:
        notif = self._notif_seleccionada
        self.query_one("#input-notif-url", Input).styles.display = (
            "block" if notif.necesita_url else "none"
        )
        self.query_one("#input-notif-token", Input).styles.display = (
            "block" if notif.necesita_token else "none"
        )
        self.query_one("#input-notif-chat", Input).styles.display = (
            "block" if notif.necesita_chat_id else "none"
        )

    def on_mount(self) -> None:
        self._actualizar_campos_notif()

    def _mostrar_error(self, mensaje: str) -> None:
        self.query_one("#setup-error", Static).update(mensaje)

    def _recoger_valores(self) -> dict[str, str]:
        api_key = self.query_one("#input-api-key", Input).value.strip()
        root = self.query_one("#input-root", Input).value.strip() or str(self._root_dir)
        dist = self.query_one("#input-dist", Input).value.strip() or f"{root}/distribucion"
        audit = self.query_one("#check-audit", Checkbox).value

        url = self.query_one("#input-notif-url", Input).value.strip()
        token = self.query_one("#input-notif-token", Input).value.strip()
        chat_id = self.query_one("#input-notif-chat", Input).value.strip()

        valores = setup_assistant.construir_valores_env(
            proveedor=self._proveedor_seleccionado,
            api_key=api_key,
            root_dir=Path(root),
            multi_agent_audit=audit,
            notification_provider=self._notif_seleccionada.id,
            notification_url=url,
            notification_token=token,
            notification_chat_id=chat_id,
        )
        valores["DEFAULT_DIST_DIR"] = dist
        return valores

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-mock":
            proveedor_mock = setup_assistant.proveedor_por_id("mock")
            if proveedor_mock is None:
                raise RuntimeError("Proveedor 'mock' no encontrado")
            valores = setup_assistant.construir_valores_env(
                proveedor=proveedor_mock,
                api_key="",
                root_dir=self._root_dir,
            )
            self.dismiss(valores)
            return

        if self._proveedor_seleccionado.env_key:
            api_key = self.query_one("#input-api-key", Input).value.strip()
            if not api_key:
                self._mostrar_error("API key requerida para el proveedor seleccionado.")
                return

        self.dismiss(self._recoger_valores())
