"""Capa de renderizado del CLI full-screen de MORGENSTERN.

CLIView centraliza toda la salida de terminal. Opera sobre un
FormattedTextControl con contenido ANSI generado por Rich, lo que permite
colores, markdown renderizado y streaming.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import shutil
import time
from collections.abc import Callable
from typing import Any

from prompt_toolkit.application import Application
from prompt_toolkit.formatted_text import ANSI, FormattedText, to_formatted_text
from prompt_toolkit.layout.controls import FormattedTextControl
from rich.align import Align
from rich.box import ROUNDED
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel
from rich.spinner import Spinner as RichSpinner
from rich.text import Text

from herramientas import __version__
from herramientas.cli_app.theme import get_prompt_toolkit_style, get_rich_theme, theme

logger = logging.getLogger("morgenstern.cli_app.view")


def _terminal_width(default: int = 120) -> int:
    """Ancho real del terminal en cada render, con fallback conservador."""
    return shutil.get_terminal_size((default, 24)).columns


def _rich_to_ansi(*objects: Any, **kwargs: Any) -> str:
    """Renderiza objetos Rich a una cadena ANSI usando el tema de MORGENSTERN."""
    buf = io.StringIO()
    console = Console(
        file=buf,
        force_terminal=True,
        width=kwargs.pop("width", _terminal_width()),
        theme=get_rich_theme(),
        highlight=False,
    )
    console.print(*objects, **kwargs)
    return buf.getvalue()


class _InlineSpinner:
    """Spinner async minimalista."""

    _frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

    def __init__(self, view: CLIView, text: str = "Procesando...") -> None:
        self.view = view
        self.text = text
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._frame_index = 0

    async def _loop(self) -> None:
        while not self._stop.is_set():
            frame = self._frames[self._frame_index % len(self._frames)]
            self._frame_index += 1
            self.view._replace_spinner_line(
                f'[bold {theme("accent_cyan")}]{frame}[/{theme("accent_cyan")}] '
                f'[dim {theme("fg_secondary")}]{self.text}[/]'
            )
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), timeout=0.08)
        self.view._remove_spinner_line()

    def start(self) -> None:
        self._stop.clear()
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            with contextlib.suppress(Exception):
                await self._task
            self._task = None


class CLIView:
    """Vista de terminal basada en Rich + prompt_toolkit FormattedTextControl."""

    def __init__(self) -> None:
        self._app: Application[Any] | None = None
        self._control: FormattedTextControl | None = None
        self._active_spinner: _InlineSpinner | None = None
        self._lines: list[str] = []
        self._spinner_line: int | None = None
        self._thinking_line: int | None = None
        self._thinking_buffer: str = ""
        self._empty_state_renderer: Callable[[], str] | None = None
        self._console = Console(
            force_terminal=True,
            width=_terminal_width(),
            theme=get_rich_theme(),
            highlight=False,
        )

    @property
    def console(self) -> Console:
        """Consola Rich asociada."""
        return self._console

    def set_app(self, app: Application[Any], control: FormattedTextControl) -> None:
        self._app = app
        self._control = control

    def reload_theme(self) -> None:
        """Recarga la consola Rich y el estilo de prompt_toolkit tras un cambio de tema."""
        from prompt_toolkit.styles import Style

        self._console = Console(
            force_terminal=True,
            width=_terminal_width(),
            theme=get_rich_theme(),
            highlight=False,
        )
        if self._app is not None:
            self._app.style = Style.from_dict(get_prompt_toolkit_style())
            self._app.invalidate()

    def set_empty_state_renderer(self, renderer: Callable[[], str] | None) -> None:
        """Registra una función que genera la pantalla de bienvenida vacía."""
        self._empty_state_renderer = renderer

    def _get_text(self) -> FormattedText:
        if not self._lines:
            empty = self._render_empty_state()
            return to_formatted_text(ANSI(empty))
        return to_formatted_text(ANSI("".join(self._lines)))

    def _render_empty_state(self) -> str:
        if self._empty_state_renderer is not None:
            return self._empty_state_renderer()
        content = Text.assemble(
            ("◆\n", f"bold {theme('fg_dim')}"),
            ("MORGENSTERN\n", f"bold {theme('fg_primary')}"),
            ("Factoría Literaria v" + __version__, f"dim {theme('fg_secondary')}"),
        )
        panel = Panel(
            Align.center(content),
            box=ROUNDED,
            border_style=theme("fg_dim"),
            padding=(1, 2),
        )
        return _rich_to_ansi(panel).rstrip("\n") + "\n"

    def _refresh(self) -> None:
        if self._app is not None:
            self._app.invalidate()

    def _append(self, ansi: str) -> None:
        self._lines.append(ansi)
        self._reset_thinking_pointer()
        self._refresh()

    def _replace_spinner_line(self, text: str) -> None:
        ansi = _rich_to_ansi(text).rstrip("\n") + "\n"
        if self._spinner_line is None or self._spinner_line >= len(self._lines):
            self._spinner_line = len(self._lines)
            self._lines.append(ansi)
        else:
            self._lines[self._spinner_line] = ansi
        self._refresh()

    def _remove_spinner_line(self) -> None:
        if self._spinner_line is not None and self._spinner_line < len(self._lines):
            self._lines.pop(self._spinner_line)
        self._spinner_line = None
        self._refresh()

    def _reset_thinking_pointer(self) -> None:
        """Desvincula el puntero de thinking tras añadir contenido normal."""
        self._thinking_line = None
        self._thinking_buffer = ""

    # ── Logs ─────────────────────────────────────────────────────────────────

    def log(
        self,
        mensaje: str,
        *,
        style: str | None = None,
        debug: bool = False,
    ) -> None:
        prefix = ""
        if debug:
            prefix = f'[dim {theme("fg_dim")}][{time.strftime("%H:%M")}][/] '
        ansi = _rich_to_ansi(f"{prefix}{mensaje}", style=style)
        self._append(ansi.rstrip("\n") + "\n")

    def log_phase(self, fase: int | str, total: int, mensaje: str) -> None:
        self.log(
            f'[bold {theme("accent_cyan")}]● Fase {fase}/{total}[/] {mensaje}',
            style=f"{theme('fg_primary')}",
        )

    def log_ok(self, mensaje: str) -> None:
        self.log(
            f'[bold {theme("accent_green")}]✓[/] {mensaje}',
            style=f"{theme('fg_primary')}",
        )

    def log_fail(self, mensaje: str) -> None:
        self.log(
            f'[bold {theme("accent_red")}]✕[/] {mensaje}',
            style=f"{theme('fg_primary')}",
        )

    def notify(self, mensaje: str, *, severity: str = "info") -> None:
        colores = {
            "error": theme("accent_red"),
            "warning": theme("accent_amber"),
            "information": theme("accent_blue"),
            "info": theme("accent_green"),
        }
        color = colores.get(severity, theme("accent_amber"))
        self._append(
            _rich_to_ansi(
                Text.from_markup(
                    f'[bold {color}]→[/] [dim {theme("fg_secondary")}]{mensaje}[/]'
                )
            ).rstrip("\n")
            + "\n"
        )

    def print_text(self, texto: str) -> None:
        ansi = _rich_to_ansi(escape(texto))
        self._append(ansi.rstrip("\n") + "\n")

    def print_markdown(self, texto: str) -> None:
        ansi = _rich_to_ansi(Markdown(texto))
        self._append(ansi.rstrip("\n") + "\n\n")

    def clear(self) -> None:
        self._lines.clear()
        self._reset_thinking_pointer()
        self._refresh()

    def render_historial_chat(self, history: list[dict[str, Any]]) -> None:
        """Re-renderiza en el área de chat un historial cargado desde disco."""
        self._lines.clear()
        self._spinner_line = None
        self._reset_thinking_pointer()
        for msg in history:
            rol = str(msg.get("rol") or msg.get("role") or "system")
            mensaje = str(msg.get("mensaje") or msg.get("content") or "")
            ts = str(msg.get("timestamp", ""))
            self.print_rich(Text.assemble(
                (f"{rol} ", f"bold {theme('fg_primary')}"),
                (f"({ts})", f"dim {theme('fg_secondary')}"),
            ))
            if mensaje:
                self.print_markdown(mensaje)
            self.print_rich(Text("─" * 60, style=f"fg:{theme('fg_dim')}"))
        self._refresh()

    # ── Spinner ──────────────────────────────────────────────────────────────

    def spinner(self, text: str = "Procesando...") -> _InlineSpinner:
        spinner = _InlineSpinner(self, text)
        self._active_spinner = spinner
        return spinner

    async def stop_spinner(self) -> None:
        if self._active_spinner:
            await self._active_spinner.stop()
            self._active_spinner = None

    # ── Streaming de respuestas ──────────────────────────────────────────────

    def render_thinking(self, token: str) -> None:
        self._thinking_buffer += escape(token)
        prefix = f'[bold {theme("accent_purple")}]⚡[/]'
        ansi = _rich_to_ansi(
            Text.from_markup(f"{prefix} {self._thinking_buffer}"),
            style=f"dim {theme('fg_secondary')} italic",
        )
        if self._thinking_line is None or self._thinking_line >= len(self._lines):
            self._thinking_line = len(self._lines)
            self._lines.append(ansi.rstrip("\n") + "\n")
        else:
            self._lines[self._thinking_line] = ansi.rstrip("\n") + "\n"
        self._refresh()

    def render_rich_spinner(self, text: str = "Procesando...") -> Live:
        from rich.live import Live

        console = Console(
            force_terminal=True,
            width=_terminal_width(),
            theme=get_rich_theme(),
            highlight=False,
        )
        return Live(RichSpinner("dots", text=text), console=console, refresh_per_second=12)

    def render_diff(self, diff_text: str, title: str = "Diff propuesto") -> None:
        """Renderiza un diff con colores de añadido/eliminado."""
        from rich.panel import Panel
        from rich.syntax import Syntax
        from rich.text import Text

        diff = diff_text or "[Sin diff para mostrar]"
        syntax = Syntax(diff, "diff", theme="monokai", line_numbers=False)
        panel = Panel(
            syntax,
            title=Text(
                f" {title} ",
                style=f"bold {theme('fg_primary')} on {theme('bg_panel')}",
            ),
            border_style=theme("fg_dim"),
            title_align="left",
        )
        ansi = _rich_to_ansi(panel)
        self._append(ansi.rstrip("\n") + "\n")

    def print_rich(self, renderable: object) -> None:
        """Renderiza cualquier objeto de Rich y lo agrega a la pantalla."""
        ansi = _rich_to_ansi(renderable)
        self._append(ansi.rstrip("\n") + "\n")

    def print_welcome(self) -> None:
        """Muestra el mensaje de bienvenida inicial en el área de chat."""
        title = Text("MORGENSTERN", style=f"bold {theme('accent_blue')}")
        subtitle = Text(
            f"v{__version__} — Factoría transmedia de IP",
            style=f"dim {theme('fg_secondary')}",
        )
        hints = (
            "Escribe un mensaje para chatear con el agente.\n"
            f'[bold {theme("accent_amber")}]/help[/] muestra la ayuda  •  '
            f'[bold {theme("accent_amber")}]Ctrl+O[/] comandos  •  '
            f'[bold {theme("accent_amber")}]Ctrl+P[/] proyectos  •  '
            f'[bold {theme("accent_amber")}]Ctrl+N[/] crear'
        )
        content = Text.assemble(title, "\n", subtitle, "\n\n", Text.from_markup(hints))
        panel = Panel(
            content,
            box=ROUNDED,
            border_style=theme("fg_dim"),
            padding=(1, 2),
            title=f'[bold {theme("accent_blue")}]Bienvenido[/]',
            title_align="left",
        )
        ansi = _rich_to_ansi(panel)
        self._lines.append(ansi.rstrip("\n") + "\n")
        self._refresh()
