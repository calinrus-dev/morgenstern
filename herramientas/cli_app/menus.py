"""Menús flotantes para el CLI full-screen de MORGENSTERN."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from prompt_toolkit.application.current import get_app
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Window
from prompt_toolkit.layout.containers import Container
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
from prompt_toolkit.layout.margins import ScrollbarMargin
from prompt_toolkit.layout.processors import BeforeInput
from prompt_toolkit.widgets import Frame

from herramientas.cli_app.commands import COMMANDS
from herramientas.cli_app.commands.base import Command
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.theme import theme
from herramientas.cli_app.view import CLIView
from herramientas.services.application_service import ApplicationService

logger = logging.getLogger("morgenstern.cli_app.menus")


class _MenuList:
    """Lista navegable de ítems."""

    def __init__(self, items: list[tuple[str, str]], on_select: Callable[[str], None]) -> None:
        self.items = items
        self.on_select = on_select
        self.selected = 0
        self._control = FormattedTextControl(
            self._get_text,
            focusable=True,
            key_bindings=self._build_key_bindings(),
        )
        self.window = Window(
            self._control,
            style="class:modal",
            wrap_lines=False,
            height=min(len(items), 16),
            right_margins=[ScrollbarMargin()],
        )

    def _build_key_bindings(self) -> KeyBindings:
        kb = KeyBindings()
        kb.add("up")(lambda event: self._move(-1))
        kb.add("down")(lambda event: self._move(1))
        kb.add("enter")(lambda event: self._select())
        return kb

    def _refresh(self) -> None:
        try:
            get_app().invalidate()
        except Exception as exc:
            logger.debug("No se pudo invalidar la app al refrescar el menú: %s", exc)

    def _move(self, delta: int) -> None:
        if not self.items:
            return
        self.selected = (self.selected + delta) % len(self.items)
        self._refresh()

    def _select(self) -> None:
        if self.items:
            self.on_select(self.items[self.selected][0])

    def _get_text(self) -> HTML:
        lines = []
        bg_selected = theme("bg_selected")
        fg_primary = theme("fg_primary")
        fg_dim = theme("fg_dim")
        accent_blue = theme("accent_blue")
        for i, (key, desc) in enumerate(self.items):
            desc_str = f" — {desc}" if desc else ""
            if i == self.selected:
                lines.append(
                    f'<span style="bg:{bg_selected} fg:{accent_blue}"> ▸ </span>'
                    f'<span style="bg:{bg_selected} fg:{fg_primary} bold">{key}</span>'
                    f'<span style="bg:{bg_selected} fg:{fg_dim}">{desc_str}</span>'
                )
            else:
                lines.append(
                    f'  <span style="fg:{fg_primary}">{key}</span>'
                    f'<span style="fg:{fg_dim}">{desc_str}</span>'
                )
        return HTML("\n".join(lines))


class BaseMenu(Frame):
    """Marco base para menús flotantes."""

    def __init__(self, title: str, body: Container, close: Callable[[], None]) -> None:
        self.close = close
        kb = KeyBindings()
        kb.add("escape")(lambda event: close())
        kb.add("c-c")(lambda event: close())
        super().__init__(
            body,
            title=HTML(
                f'<span style="fg:{theme("fg_primary")} bold">{title}</span>'
            ),
            style="class:modal",
            modal=True,
            width=50,
            key_bindings=kb,
        )


class CommandPalette(BaseMenu):
    """Paleta de comandos slash."""

    def __init__(self, session: MorgenSession, view: CLIView, close: Callable[[], None]) -> None:
        self.session = session
        self.view = view
        self._close = close
        self._all_items = sorted(
            (name, cmd.description)
            for name, cmd in COMMANDS.items()
            if self._visible(cmd)
        )
        self._filtered = self._all_items[:]
        self._list = _MenuList(self._filtered, self._execute)
        self._filter_buffer = Buffer(on_text_changed=self._on_filter)
        filter_input = Window(
            BufferControl(
                buffer=self._filter_buffer,
                focusable=True,
                key_bindings=self._filter_key_bindings(),
                input_processors=[
                    BeforeInput(
                        HTML(
                            f'<span style="fg:{theme("fg_dim")}">Filtrar › </span>'
                        )
                    )
                ],
            ),
            height=1,
            style="class:input-bar",
        )
        body = HSplit([filter_input, self._list.window])
        super().__init__("⌘ Comandos", body, close)

    def _filter_key_bindings(self) -> KeyBindings:
        kb = KeyBindings()
        kb.add("escape")(lambda event: self._close())
        kb.add("down")(lambda event: event.app.layout.focus(self._list.window))
        return kb

    def _visible(self, cmd: Command) -> bool:
        if cmd.requires == "none":
            return True
        if cmd.requires == "proyecto":
            return self.session.active_project is not None
        if cmd.requires == "capitulo":
            nodo = self.session.active_node
            return bool(
                nodo is not None
                and getattr(nodo, "proyecto", None)
                and getattr(nodo, "arco", None)
                and getattr(nodo, "capitulo", None)
            )
        return True

    def _on_filter(self, buffer: Buffer) -> None:
        query = buffer.text.lower()
        self._filtered = [
            (name, desc)
            for name, desc in self._all_items
            if query in name.lower() or query in desc.lower()
        ]
        self._list.items = self._filtered
        self._list.selected = 0
        self._list.window.height = min(len(self._filtered), 16)
        self._list._refresh()

    def _execute(self, name: str) -> None:
        self._close()
        try:
            buffer = get_app().current_buffer
            buffer.text = f"/{name} "
            buffer.cursor_position = len(buffer.text)
        except Exception as exc:
            logger.debug("No se pudo insertar el comando en el input: %s", exc)
            self.view.notify(f"Escribe el comando y pulsa Enter: /{name}")


class ProjectMenu(BaseMenu):
    """Menú de selección de proyecto."""

    def __init__(self, session: MorgenSession, view: CLIView, close: Callable[[], None]) -> None:
        self.session = session
        self.view = view
        self._close = close
        proyectos = [p.name for p in ApplicationService.listar_proyectos()]
        items = [(name, "proyecto") for name in proyectos]
        items.insert(0, ("__nuevo__", "crear nuevo proyecto"))
        self._list = _MenuList(items, self._select)
        super().__init__("◆ Proyectos", self._list.window, close)

    def _select(self, key: str) -> None:
        self._close()
        if key == "__nuevo__":
            self.view.notify("Usa /init <slug> [--nombre N] para crear un proyecto")
        else:
            self.session.set_active_project(key)
            self.view.notify(f"Proyecto activo: {key}")


class SessionMenu(BaseMenu):
    """Menú de selección de sesión."""

    def __init__(self, session: MorgenSession, view: CLIView, close: Callable[[], None]) -> None:
        self.session = session
        self.view = view
        self._close = close
        items: list[tuple[str, str]] = [("default", "sesión por defecto")]
        nodo = session.active_node
        if nodo:
            chat_dir = getattr(nodo, "ruta", None)
            if chat_dir:
                chats = (Path(chat_dir) / ".agentes" / "chats").glob("*.json")
                items.extend((p.stem, "chat guardado") for p in sorted(chats))
        items.append(("__nueva__", "crear nueva sesión"))
        self._list = _MenuList(items, self._select)
        super().__init__("◉ Sesiones", self._list.window, close)

    def _select(self, key: str) -> None:
        self._close()
        if key == "__nueva__":
            self.view.notify("Usa /sesiones <nombre> para cambiar de sesión")
            return
        try:
            self.session.set_chat_session(key)
        except (ValueError, AttributeError) as exc:
            self.view.notify(f"Sesión inválida: {exc}", severity="error")
            return
        self.session.chat_history = self.session.load_chat(key)
        self._refrescar_vista_chat()
        self.view.notify(f"Sesión activa: {key}")

    def _refrescar_vista_chat(self) -> None:
        """Re-renderiza el historial cargado en el área de chat."""
        refrescar = getattr(self.view, "render_historial_chat", None)
        if callable(refrescar):
            refrescar(self.session.chat_history)
            return
        try:
            get_app().invalidate()
        except Exception as exc:
            logger.debug("No se pudo refrescar la vista del chat: %s", exc)


class CreateMenu(BaseMenu):
    """Menú rápido de creación."""

    def __init__(self, session: MorgenSession, view: CLIView, close: Callable[[], None]) -> None:
        self.session = session
        self.view = view
        self._close = close
        items = [
            ("proyecto", "/init <slug> [--nombre N]"),
            ("arco", "/arco <proyecto> <slug> <título>"),
            ("capítulo", "/capitulo <proyecto> <arco> <slug> <título>"),
            ("personaje", "/personaje <proyecto> <nombre> [--rol R]"),
        ]
        self._list = _MenuList(items, self._select)
        super().__init__("✚ Crear", self._list.window, close)

    def _select(self, key: str) -> None:
        self._close()
        self.view.notify(f"Seleccionado: {key}. Escribe el comando en el input.")
