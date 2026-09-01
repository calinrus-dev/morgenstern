"""Bucle principal full-screen del CLI de MORGENSTERN.

MorgenCLI construye una aplicación prompt_toolkit de pantalla completa con:
- Header superior con contexto activo.
- Área de chat scrollable.
- Barra de input fija en la parte inferior.
- Statusline inferior oscura.
- Menús flotantes para comandos, proyectos, sesiones y creación.
"""

from __future__ import annotations

import asyncio
import html
import logging
from typing import Any

from prompt_toolkit.application import Application
from prompt_toolkit.application.current import get_app
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.completion import DynamicCompleter
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings, KeyPressEvent
from prompt_toolkit.layout import (
    DynamicContainer,
    Float,
    FloatContainer,
    HSplit,
    Layout,
    VSplit,
    Window,
    WindowAlign,
)
from prompt_toolkit.layout.containers import AnyContainer
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
from prompt_toolkit.layout.dimension import Dimension
from prompt_toolkit.layout.margins import ScrollbarMargin
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.output import Output
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import Frame

from herramientas import __version__, config, setup_assistant
from herramientas.cli_app.chat import enviar_chat_stream
from herramientas.cli_app.commands import COMMANDS
from herramientas.cli_app.commands.base import Command
from herramientas.cli_app.completer import SlashCommandCompleter
from herramientas.cli_app.menus import (
    BaseMenu,
    CommandPalette,
    CreateMenu,
    ProjectMenu,
    SessionMenu,
)
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.statusline import build_statusline_data
from herramientas.cli_app.theme import get_prompt_toolkit_style, theme
from herramientas.cli_app.view import CLIView, _rich_to_ansi

logger = logging.getLogger("morgenstern.cli_app.app")

APP_STYLE = Style.from_dict(get_prompt_toolkit_style())


class MorgenCLI:
    """Aplicación CLI full-screen de MORGENSTERN."""

    def __init__(
        self,
        *,
        llm_provider: str | None = None,
        llm_model: str | None = None,
        mostrar_setup: bool = True,
        output: Output | None = None,
    ) -> None:
        self.session = MorgenSession(llm_provider=llm_provider, llm_model=llm_model)
        self.view = CLIView()
        self._mostrar_setup = mostrar_setup
        self._running = True
        self._task_group: asyncio.TaskGroup | None = None
        self._output = output

        self._chat_control = FormattedTextControl(
            lambda: self.view._get_text(),
            focusable=False,
        )
        self._input_history = InMemoryHistory()
        self._input_buffer = Buffer(
            multiline=True,
            completer=DynamicCompleter(self._get_completer),
            complete_while_typing=True,
            accept_handler=self._on_input_accept,
            history=self._input_history,
        )

        self._active_menu: BaseMenu | None = None
        self._menu_container = DynamicContainer(self._get_menu_container)

        self._bindings = self._build_bindings()
        self._app = self._build_app()
        self.view.set_app(self._app, self._chat_control)
        self.view.set_empty_state_renderer(self._render_empty_state)

    def _build_bindings(self) -> KeyBindings:
        kb = KeyBindings()
        kb.add("c-c")(lambda event: self._exit())
        kb.add("c-d")(lambda event: self._exit())
        kb.add("c-q")(lambda event: self._exit())
        kb.add("c-o", filter=~Condition(lambda: self._active_menu is not None))(
            lambda event: self._show_command_palette()
        )
        kb.add("c-p", filter=~Condition(lambda: self._active_menu is not None))(
            lambda event: self._show_project_menu()
        )
        kb.add("c-s", filter=~Condition(lambda: self._active_menu is not None))(
            lambda event: self._show_session_menu()
        )
        kb.add("c-n", filter=~Condition(lambda: self._active_menu is not None))(
            lambda event: self._show_create_menu()
        )
        kb.add("escape")(lambda event: self._close_menu())

        # Input multilínea: Enter envía, Ctrl+E inserta salto de línea.
        kb.add("enter")(lambda event: event.current_buffer.validate_and_handle())
        kb.add("c-e")(lambda event: event.current_buffer.insert_text("\n"))

        # Historial: flechas arriba/abajo navegan cuando el cursor está en el borde.
        @kb.add("up")
        def _up(event: KeyPressEvent) -> None:
            buf = event.current_buffer
            if buf.document.on_first_line:
                buf.history_backward()
            else:
                buf.auto_up()

        @kb.add("down")
        def _down(event: KeyPressEvent) -> None:
            buf = event.current_buffer
            if buf.document.on_last_line:
                buf.history_forward()
            else:
                buf.auto_down()

        return kb

    def _build_app(self) -> Application[Any]:
        header = self._build_header()
        sidebar_frame = self._build_sidebar_frame()
        chat_frame = self._build_chat_frame()
        self._input_bar_container = DynamicContainer(lambda: self._build_input_bar())
        statusline = self._build_statusline()

        root = FloatContainer(
            content=HSplit(
                [
                    header,
                    VSplit(
                        [
                            sidebar_frame,
                            Window(width=1, char="│", style="class:separator"),
                            chat_frame,
                        ],
                        padding=0,
                    ),
                    self._input_bar_container,
                    statusline,
                ],
                padding=0,
            ),
            floats=[
                Float(
                    content=self._menu_container,
                    top=4,
                    left=4,
                    right=4,
                    bottom=4,
                ),
                Float(
                    content=CompletionsMenu(max_height=8),
                    xcursor=True,
                    ycursor=True,
                ),
            ],
        )

        return Application(
            layout=Layout(root),
            style=APP_STYLE,
            key_bindings=self._bindings,
            mouse_support=True,
            full_screen=True,
            refresh_interval=0.5,
            output=self._output,
        )

    def _build_header(self) -> VSplit:
        brand_ctrl = FormattedTextControl(
            HTML(
                f'<span style="fg:{theme("fg_primary")} bold">◆ MORGENSTERN</span>'
                f'<span style="fg:{theme("fg_dim")}"> v{__version__}</span>'
            )
        )
        context_ctrl = FormattedTextControl(
            lambda: HTML(
                f'<span style="fg:{theme("fg_secondary")}">'
                f" {self._header_context_text} </span>"
            )
        )
        return VSplit(
            [
                Window(brand_ctrl, width=20, height=1, style="class:header"),
                Window(height=1, style="class:header"),
                Window(
                    context_ctrl,
                    height=1,
                    align=WindowAlign.RIGHT,
                    style="class:header-context",
                ),
            ],
            height=1,
            style="class:header",
        )

    @property
    def _header_context_text(self) -> str:
        if self.session.active_project:
            parts = [self.session.active_project]
            nodo = self.session.active_node
            if nodo:
                if getattr(nodo, "arco", None):
                    parts.append(nodo.arco)
                if getattr(nodo, "capitulo", None):
                    parts.append(nodo.capitulo)
            return " > ".join(parts)
        return "sin proyecto"

    def _mode_dot_color(self) -> str:
        from herramientas.services import FlightMode

        modo = self.session.state_machine.modo
        mapping = {
            FlightMode.MANUAL: theme("accent_amber"),
            FlightMode.PLANNING: theme("accent_orange"),
            FlightMode.AUTO_RUNNING: theme("accent_green"),
            FlightMode.AUTO_HALTED: theme("accent_red"),
            FlightMode.WAITING_HUMAN: theme("accent_cyan"),
        }
        return mapping.get(modo, theme("accent_amber"))

    def _get_sidebar_text(self) -> HTML:
        sep = "─" * 24
        max_val = 22
        fg_primary = theme("fg_primary")
        fg_secondary = theme("fg_secondary")
        fg_dim = theme("fg_dim")
        accent_blue = theme("accent_blue")
        accent_purple = theme("accent_purple")
        accent_green = theme("accent_green")
        accent_cyan = theme("accent_cyan")
        accent_red = theme("accent_red")

        def truncate(value: str) -> str:
            if len(value) > max_val:
                return value[:max_val] + "…"
            return value

        lines: list[str] = [
            f'<span style="fg:{fg_primary} bold">◆ MORGENSTERN</span>',
            f'<span style="fg:{fg_dim}">  {sep}</span>',
            "",
        ]

        if not self.session.active_project:
            lines.extend([
                f'<span style="fg:{fg_dim} italic">  Sin proyecto activo</span>',
                "",
                f'<span style="fg:{accent_blue} bold">  Ctrl+P</span> '
                f'<span style="fg:{fg_secondary}">Abrir proyecto</span>',
                f'<span style="fg:{accent_blue} bold">  Ctrl+N</span> '
                f'<span style="fg:{fg_secondary}">Crear nuevo</span>',
                f'<span style="fg:{accent_blue} bold">  Ctrl+O</span> '
                f'<span style="fg:{fg_secondary}">Comandos</span>',
                f'<span style="fg:{fg_dim}">  {sep}</span>',
            ])
            return HTML("\n".join(lines))

        nodo = self.session.active_node
        proyecto = html.escape(self.session.active_project)
        arco = html.escape(getattr(nodo, "arco", "") or "—")
        capitulo = html.escape(getattr(nodo, "capitulo", "") or "—")
        nodo_text = f"{arco} › {capitulo}" if nodo else "—"

        lines.extend([
            f'<span style="fg:{fg_secondary}">  PROYECTO</span>',
            f'<span style="fg:{fg_primary} bold">  {truncate(proyecto)}</span>',
            "",
            f'<span style="fg:{fg_secondary}">  NODO</span>',
            f'<span style="fg:{fg_primary} bold">  {truncate(nodo_text)}</span>',
            "",
            f'<span style="fg:{self._mode_dot_color()}">  ●</span> '
            f'<span style="fg:{fg_primary} bold">{self.session.state_machine.modo.name}</span>',
            "",
            f'<span style="fg:{fg_dim}">  {sep}</span>',
            "",
            f'<span style="fg:{fg_secondary}">  ⚒ PALANCAS</span>',
            f'<span style="fg:{accent_purple}">  R·E·A·P·L·V</span>',
            "",
            f'<span style="fg:{fg_dim}">  {sep}</span>',
            "",
            f'<span style="fg:{fg_secondary}">  TAREAS</span>',
        ])

        has_tasks = False
        if self.session.task_registry:
            try:
                pendientes = self.session.task_registry.listar()
                if pendientes:
                    has_tasks = True
                    for t in pendientes[:5]:
                        name = html.escape(t.descripcion or t.id)
                        name = truncate(name)
                        status = t.status.value
                        if status == "completed":
                            checkbox = f'<span style="fg:{accent_green}">[x]</span>'
                        elif status == "running":
                            checkbox = f'<span style="fg:{accent_cyan}">[/]</span>'
                        elif status == "failed":
                            checkbox = f'<span style="fg:{accent_red}">[!]</span>'
                        else:
                            checkbox = f'<span style="fg:{fg_dim}">[ ]</span>'
                        lines.append(f'  {checkbox} {name}')
            except Exception as exc:
                logger.debug("No se pudieron listar tareas para el sidebar: %s", exc)
        if not has_tasks:
            lines.append(f'<span style="fg:{fg_dim}">  (ninguna)</span>')

        lines.append(f'<span style="fg:{fg_dim}">  {sep}</span>')
        return HTML("\n".join(lines))

    def _build_sidebar_frame(self) -> Frame:
        self._sidebar_control = FormattedTextControl(
            lambda: self._get_sidebar_text(),
            focusable=False,
        )
        body = Window(
            self._sidebar_control,
            style="class:sidebar",
            wrap_lines=True,
        )
        return Frame(
            body=body,
            style="class:sidebar-frame",
            width=26,
        )

    def _build_chat_frame(self) -> Frame:
        chat_window = Window(
            self._chat_control,
            style="class:chat-area",
            wrap_lines=True,
            right_margins=[ScrollbarMargin()],
            allow_scroll_beyond_bottom=True,
        )
        return Frame(
            body=chat_window,
            style="class:chat-frame",
        )

    def _build_input_bar(self) -> VSplit:
        prompt_ctrl = FormattedTextControl(
            HTML(f'<span style="fg:{theme("accent_cyan")} bold">› </span>')
        )
        input_control = BufferControl(
            buffer=self._input_buffer,
            focusable=True,
        )
        line_count = self._input_buffer.text.count("\n") + 1
        preferred_height = min(max(line_count, 1), 5)
        height = Dimension(min=1, max=5, preferred=preferred_height)
        return VSplit(
            [
                Window(prompt_ctrl, width=3, height=height, style="class:input-bar"),
                Window(input_control, height=height, style="class:input-bar"),
            ],
            height=height,
            style="class:input-bar",
        )

    def _build_statusline(self) -> VSplit:
        return build_statusline_data(self.session)

    def _render_empty_state(self) -> str:
        from rich.align import Align
        from rich.panel import Panel
        from rich.text import Text

        if self.session.active_project:
            content = Text(
                "Escribe un mensaje para comenzar.\n"
                "El contexto del proyecto se cargará automáticamente.",
                style=f"dim {theme('fg_secondary')} italic",
            )
        else:
            content = Text.assemble(
                ("◆\n", f"bold {theme('fg_dim')}"),
                ("MORGENSTERN\n", f"bold {theme('fg_primary')}"),
                (f"Factoría Literaria v{__version__}\n\n", f"dim {theme('fg_secondary')}"),
                ("Ctrl+P ", f"bold {theme('accent_blue')}"),
                ("proyectos  ", f"{theme('fg_secondary')}"),
                ("Ctrl+S ", f"bold {theme('accent_blue')}"),
                ("sesiones\n", f"{theme('fg_secondary')}"),
                ("Ctrl+N ", f"bold {theme('accent_blue')}"),
                ("crear  ", f"{theme('fg_secondary')}"),
                ("Ctrl+O ", f"bold {theme('accent_blue')}"),
                ("comandos\n", f"{theme('fg_secondary')}"),
                ("Esc ", f"bold {theme('accent_blue')}"),
                ("cerrar menú  ", f"{theme('fg_secondary')}"),
                ("/help ", f"bold {theme('accent_blue')}"),
                ("ayuda", f"{theme('fg_secondary')}"),
            )
        panel = Panel(
            Align.center(content),
            border_style=theme("fg_dim"),
            padding=(1, 2),
        )
        return _rich_to_ansi(panel).rstrip("\n") + "\n"

    def _get_completer(self) -> SlashCommandCompleter:
        return SlashCommandCompleter(COMMANDS, self.session)

    def _on_input_accept(self, buffer: Buffer) -> bool:
        text = buffer.text.strip("\n").strip("\r")
        if not text.strip():
            buffer.reset()
            return False
        buffer.reset()
        if self._task_group is not None:
            self._task_group.create_task(self._dispatch(text))
        else:
            asyncio.create_task(self._dispatch(text))
        return False

    async def _dispatch(self, text: str) -> None:
        if text in {"/exit", "/quit", "/q"}:
            self._exit()
            return
        if text.startswith("/"):
            partes = text[1:].split()
            if not partes:
                return
            name = partes[0].lower()
            args = partes[1:]
            cmd = COMMANDS.get(name)
            if cmd is None:
                self.view.log_fail(f"Comando desconocido: /{name}")
                return
            await self._run_command(name, args, cmd)
        else:
            await self._handle_chat(text)

    async def _run_command(self, name: str, args: list[str], cmd: Command) -> None:
        try:
            await cmd.handler(self.session, args, self.view)
        except Exception as exc:
            logger.exception("Error ejecutando /%s", name)
            self.view.log_fail(f"Error en /{name}: {exc}")

    async def _handle_chat(self, mensaje: str) -> None:
        try:
            await enviar_chat_stream(self.session, mensaje, self.view)
        except Exception as exc:
            logger.exception("Error en chat")
            self.view.log_fail(f"Error en chat: {exc}")

    def _show_command_palette(self) -> None:
        self._active_menu = CommandPalette(self.session, self.view, self._close_menu)
        self._app.layout.focus(self._active_menu)

    def _show_project_menu(self) -> None:
        self._active_menu = ProjectMenu(self.session, self.view, self._close_menu)
        self._app.layout.focus(self._active_menu)

    def _show_session_menu(self) -> None:
        self._active_menu = SessionMenu(self.session, self.view, self._close_menu)
        self._app.layout.focus(self._active_menu)

    def _show_create_menu(self) -> None:
        self._active_menu = CreateMenu(self.session, self.view, self._close_menu)
        self._app.layout.focus(self._active_menu)

    def _close_menu(self) -> None:
        self._active_menu = None
        self._app.layout.focus(self._input_buffer)

    def _get_menu_container(self) -> AnyContainer:
        if self._active_menu is None:
            return Window(width=0, height=0)
        return self._active_menu

    def _exit(self) -> None:
        self._running = False
        get_app().exit()

    async def _setup_inicial(self) -> None:
        if not self._mostrar_setup:
            return
        if setup_assistant.es_configuracion_minima_valida():
            return
        self.view.log(
            "No se detectó configuración de LLM. Iniciando asistente...",
            style="warning",
        )
        from herramientas import paths as paths_mod

        valores = setup_assistant.configuracion_interactiva(
            env_path=paths_mod.ROOT_DIR / ".env",
            root_dir=paths_mod.ROOT_DIR,
        )
        setup_assistant.aplicar_a_entorno(valores)

    async def run(self) -> int:
        """Punto de entrada principal."""
        config.configurar_logging()
        await self._setup_inicial()
        try:
            async with asyncio.TaskGroup() as tg:
                self._task_group = tg
                await self._app.run_async()
        except asyncio.CancelledError:
            logger.debug("Bucle principal cancelado durante el shutdown")
        except Exception as exc:
            logger.exception("Error en el bucle principal")
            self.view.log_fail(f"Error crítico: {exc}")
        finally:
            self._running = False
        return 0
