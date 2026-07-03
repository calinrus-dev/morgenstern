"""Panel de chat del agente con historial, entrada y visualización de pensamiento."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from textual.containers import Vertical
from textual.events import Key, Paste
from textual.widgets import Collapsible, Input, RichLog, Static


class ChatInput(Input):
    """Input de chat que intercepta pegados multilínea o largos y los unifica visualmente."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.pasted_text: str | None = None
        self.placeholder_text: str | None = None

        # Propiedades de archivos adjuntos
        self.attached_file_path: str | None = None
        self.attached_file_content: str | None = None
        self.attached_placeholder: str | None = None

    async def adjuntar_archivo(self) -> None:
        """Abre diálogo nativo de archivo en un hilo para no bloquear la TUI."""
        def selector_nativo() -> str | None:
            try:
                import tkinter as tk
                from tkinter import filedialog
                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                file_path = filedialog.askopenfilename(
                    parent=root,
                    title="Seleccionar archivo para adjuntar",
                    filetypes=[
                        (
                            "Archivos de texto",
                            "*.txt;*.md;*.json;*.py;*.csv;*.xml;*.yaml;*.yml;*.txt",
                        ),
                        ("Todos los archivos", "*.*"),
                    ]
                )
                root.destroy()
                return file_path or None
            except Exception:
                return None

        self.app.notify("Abriendo explorador de archivos nativo...", title="Adjuntar")
        path_seleccionado = await asyncio.to_thread(selector_nativo)

        if not path_seleccionado:
            self.app.notify(
                "Selección de archivo cancelada o no disponible.",
                title="Adjuntar",
                severity="warning",
            )
            return

        try:
            ruta = Path(path_seleccionado)
            contenido = ruta.read_text(encoding="utf-8", errors="replace")
            self.attached_file_path = str(ruta.absolute())
            self.attached_file_content = contenido
            self.attached_placeholder = f"[Archivo adjunto: {ruta.name}]"
            self.value = self.attached_placeholder
            self.cursor_position = len(self.value)
            self.app.notify(f"Archivo '{ruta.name}' adjuntado correctamente.", title="Adjuntar")
        except Exception as e:
            self.app.notify(f"No se pudo leer el archivo: {e}", title="Adjuntar", severity="error")

    def _on_paste(self, event: Paste) -> None:
        text = event.text
        if "\n" in text or len(text) > 80:
            event.stop()
            num_lines = len(text.splitlines())
            self.pasted_text = text
            self.placeholder_text = f"[Texto pegado ({num_lines} líneas)]"
            self.value = self.placeholder_text
            self.cursor_position = len(self.value)
        else:
            super()._on_paste(event)

    async def _on_key(self, event: Key) -> None:
        # Caso 1: Marcador de pegado de texto activo
        if self.pasted_text and self.value == self.placeholder_text:
            if event.key in ("enter", "submit"):
                return

            # Borrado
            if event.key in ("backspace", "delete"):
                event.stop()
                self.pasted_text = None
                self.placeholder_text = None
                self.value = ""
                return

            # Sobrescritura imprimible
            if event.is_printable:
                event.stop()
                self.pasted_text = None
                self.placeholder_text = None
                self.value = ""
                if event.character:
                    self.value = event.character
                    self.cursor_position = 1
                return

        # Caso 2: Marcador de archivo adjunto activo
        if self.attached_file_path and self.value == self.attached_placeholder:
            if event.key in ("enter", "submit"):
                return

            # Borrado
            if event.key in ("backspace", "delete"):
                event.stop()
                self.attached_file_path = None
                self.attached_file_content = None
                self.attached_placeholder = None
                self.value = ""
                return

            # Sobrescritura imprimible
            if event.is_printable:
                event.stop()
                self.attached_file_path = None
                self.attached_file_content = None
                self.attached_placeholder = None
                self.value = ""
                if event.character:
                    self.value = event.character
                    self.cursor_position = 1
                return

    @property
    def real_value(self) -> str:
        if self.pasted_text and self.value == self.placeholder_text:
            return self.pasted_text
        if self.attached_file_path and self.value == self.attached_placeholder:
            nombre = Path(self.attached_file_path).name
            ext = Path(self.attached_file_path).suffix.lstrip(".") or "text"
            return (
                f"[Archivo adjunto: {nombre}]\n"
                f"Ruta: {self.attached_file_path}\n\n"
                f"CONTENIDO:\n```{ext}\n{self.attached_file_content}\n```"
            )
        return self.value


class ChatPanel(Vertical):
    """Contenedor del chat: historial, input y acordeón de pensamiento."""

    def compose(self) -> Any:
        yield RichLog(id="chat-log", wrap=True, markup=True)
        yield ChatInput(placeholder="Escribe un mensaje para el agente...", id="chat-input")

    def escribir(self, mensaje: str, *, shrink: bool = False) -> None:
        """Escribe una línea en el historial de chat."""
        self.query_one("#chat-log", RichLog).write(mensaje, shrink=shrink)

    def mostrar_pensamiento(self, pensamiento: str) -> None:
        """Muestra el razonamiento del modelo en un acordeón plegable."""
        collapsible = Collapsible(
            Static(pensamiento, classes="pensamiento-contenido"),
            title="💭 Pensamiento del modelo",
            classes="pensamiento-acordeon",
        )
        self.mount(collapsible, before="#chat-input")


