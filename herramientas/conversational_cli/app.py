"""Aplicación TUI full-screen del CLI conversacional de MORGENSTERN con Textual."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime
from typing import Any, cast

from rich.align import Align
from rich.console import RenderableType
from rich.panel import Panel
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import Key, MouseScrollDown, MouseScrollUp, Paste
from textual.message import Message as TextualMessage
from textual.reactive import reactive
from textual.theme import Theme as TextualTheme
from textual.widget import Widget
from textual.widgets import Button, Input, OptionList, Static, TextArea
from textual.widgets.option_list import Option

from herramientas import __version__
from herramientas.conversational_cli import theme as theme_mod
from herramientas.conversational_cli.agent_controller import AgentController
from herramientas.conversational_cli.command_runtime import (
    CommandContext,
    fallback_status,
)
from herramientas.conversational_cli.commands import execute_command
from herramientas.conversational_cli.global_tools import MODELOS_POR_PROVEEDOR
from herramientas.conversational_cli.input_handler import COMMANDS, parse_input
from herramientas.conversational_cli.message_store import Message, ToolCallMessage
from herramientas.conversational_cli.models import TodoItem, TodoStatus
from herramientas.conversational_cli.pickers import PickerItem, PickerModal
from herramientas.conversational_cli.renderer import (
    ChatRenderable,
    Renderer,
    StreamingMessage,
    fusionar_pensamiento,
)
from herramientas.conversational_cli.session import ConversationalSession
from herramientas.services.use_cases import UseCaseCallbacks

logger = logging.getLogger("morgenstern.conversational_cli.app")


class Submit(TextualMessage):
    """Mensaje interno que pide el envío del input actual."""

    bubble = True


class SnippetTextArea(TextArea):
    """TextArea que colapsa pegados multilínea en snippets borrables de una vez."""

    BINDINGS = [
        Binding("ctrl+enter", "submit", "Send"),
        Binding("ctrl+j", "submit", "Send"),
        Binding("backspace", "smart_backspace", "Delete snippet"),
        Binding("delete", "smart_delete", "Delete snippet"),
    ]

    def on_key(self, event: Key) -> None:
        """Intercepta Enter/Shift+Enter y delega navegación del autocompletador."""
        app = cast("MorgenTextualApp", self.app)
        if app._handle_completer_key(event):
            return

        if event.key == "enter":
            self.action_submit()
            event.stop()
            event.prevent_default()
        elif event.key == "shift+enter":
            self.action_insert_newline()
            event.stop()
            event.prevent_default()

    SNIPPET_RE = re.compile(r"\[Pasted Text \d+ líneas\]")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._snippets: dict[str, str] = {}
        self._snippet_counter = 0

    async def _on_paste(self, event: Paste) -> None:
        if self.read_only:
            return
        lines = event.text.splitlines()
        if len(lines) <= 1:
            result = self._replace_via_keyboard(event.text, *self.selection)
            if result:
                self.move_cursor(result.end_location)
            return

        self._snippet_counter += 1
        marker = f"[Pasted Text {len(lines)} líneas]"
        self._snippets[marker] = event.text
        edit = self.insert(marker, self.selection.start)
        self.move_cursor(edit.end_location)
        self.focus()

    def action_submit(self) -> None:
        """Pide al padre que envíe el contenido actual."""
        self.post_message(Submit())

    def action_insert_newline(self) -> None:
        """Inserta una nueva línea en el cursor ( Shift+Enter )."""
        edit = self.insert("\n", self.selection.start)
        self.move_cursor(edit.end_location)

    def action_smart_backspace(self) -> None:
        if not self._delete_adjacent_snippet(before=True):
            self.action_delete_left()

    def action_smart_delete(self) -> None:
        if not self._delete_adjacent_snippet(before=False):
            self.action_delete_right()

    def _delete_adjacent_snippet(self, *, before: bool) -> bool:
        row, col = self.cursor_location
        lines = self.text.splitlines()
        if not (0 <= row < len(lines)):
            return False
        line = lines[row]
        for match in self.SNIPPET_RE.finditer(line):
            if before and match.end() == col:
                self.replace("", (row, match.start()), (row, col))
                return True
            if not before and match.start() == col:
                self.replace("", (row, col), (row, match.end()))
                return True
        return False

    def expand_snippets(self, text: str) -> str:
        if not self._snippets:
            return text

        def repl(match: re.Match[str]) -> str:
            return self._snippets.get(match.group(0), match.group(0))

        return self.SNIPPET_RE.sub(repl, text)

    def clear_snippets(self) -> None:
        self._snippets.clear()


class ChatMessage(Static):
    """Widget individual para un mensaje o evento del chat."""

    def __init__(self, renderable: RenderableType, *, classes: str = "") -> None:
        super().__init__(renderable, classes=classes)


class StatusBar(Static):
    """Barra inferior con estado del proyecto, modelo y métricas."""

    status_text: reactive[str] = reactive("")

    def watch_status_text(self, text: str) -> None:
        self.update(text)


class WorkingPanel(Vertical):
    """Panel contextual que muestra modo, paso activo y herramienta en uso."""

    def compose(self) -> ComposeResult:
        with Horizontal(classes="working-row"):
            yield Static("CHAT", id="mode-badge")
            yield Static("", id="step-text")
            yield Static("", id="tool-badge")

    def on_mount(self) -> None:
        self._mode_badge = self.query_one("#mode-badge", Static)
        self._step_text = self.query_one("#step-text", Static)
        self._tool_badge = self.query_one("#tool-badge", Static)

    def set_mode(self, mode: str) -> None:
        if not self._is_mounted or not hasattr(self, "_mode_badge"):
            return
        style = {
            "CHAT": theme_mod.THEME.primary,
            "THINKING": theme_mod.THEME.thinking_color,
            "TOOL": theme_mod.THEME.assistant_color,
            "AUTO": theme_mod.THEME.active_color,
        }.get(mode, theme_mod.THEME.muted)
        self._mode_badge.update(Text(mode, style=f"bold {style}"))

    def set_step(self, text: str) -> None:
        if not self._is_mounted or not hasattr(self, "_step_text"):
            return
        self._step_text.update(text)

    def set_tool(self, name: str) -> None:
        if not self._is_mounted or not hasattr(self, "_tool_badge"):
            return
        self._tool_badge.update(
            Text(f"🔧 {name}", style=f"bold {theme_mod.THEME.thinking_color}") if name else ""
        )


class ChatPane(VerticalScroll):
    """Área de chat scrollable anclada al fondo.

    Usa ``anchor()`` de Textual: mientras el usuario está al final, el scroll
    sigue al contenido nuevo; en cuanto sube a leer el historial, el ancla se
    libera y NADA (tokens, mensajes nuevos o errores) mueve su vista. Cuando
    llega contenido estando desanclado se muestra el indicador flotante
    ``#jump-bottom``; al pulsarlo (o volver al fondo) se reanuda el anclaje.
    """

    can_focus = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._pinned = True
        self._pending_new = False

    def on_mount(self) -> None:
        self.anchor()

    def add(
        self, content: RenderableType | Widget, *, classes: str = ""
    ) -> None:
        if isinstance(content, Widget):
            self.mount(content)
        else:
            self.mount(ChatMessage(content, classes=classes))
        self.content_grew()

    def content_grew(self) -> None:
        """Avisa de que el chat ha crecido (mensaje nuevo o token de streaming).

        Si el usuario está desanclado se muestra el indicador de nuevos
        mensajes; si está al fondo, el propio ``anchor()`` se encarga de
        mantener el scroll abajo sin intervención.
        """
        if not self._pinned:
            self._set_jump_indicator(True)

    def jump_to_bottom(self) -> None:
        """Vuelve al fondo del chat y oculta el indicador de nuevos mensajes."""
        self._pinned = True
        self._set_jump_indicator(False)
        self.scroll_end(animate=False)

    def release_anchor(self) -> None:
        """Textual libera el ancla cuando el usuario hace scroll manual."""
        self._pinned = False
        super().release_anchor()

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        super().watch_scroll_y(old_value, new_value)
        if self.scroll_y >= self.max_scroll_y:
            # El usuario ha vuelto al fondo: el ancla nativa se reengancha
            # (``_check_anchor``) y el indicador ya no es necesario.
            self._pinned = True
            self._set_jump_indicator(False)

    def _set_jump_indicator(self, visible: bool) -> None:
        if visible == self._pending_new:
            return
        self._pending_new = visible
        app = self.app
        if getattr(app, "_is_mounted", False):
            indicator = app.query_one("#jump-bottom", Button)
            indicator.styles.display = "block" if visible else "none"

    def on_mouse_scroll_down(self, event: MouseScrollDown) -> None:
        """Asegura que la rueda del ratón siempre controle el chat."""
        self.scroll_down()
        event.stop()

    def on_mouse_scroll_up(self, event: MouseScrollUp) -> None:
        """Asegura que la rueda del ratón siempre controle el chat."""
        self.scroll_up()
        event.stop()


class SlashCompleter(Vertical):
    """Popup de autocompletado para comandos slash."""

    def compose(self) -> ComposeResult:
        yield OptionList(id="options")

    @property
    def option_list(self) -> OptionList:
        return self.query_one("#options", OptionList)

    def update(self, commands: list[str]) -> None:
        option_list = self.option_list
        option_list.clear_options()
        option_list.add_options([Option(cmd) for cmd in commands])
        if option_list.option_count:
            option_list.highlighted = 0

    @property
    def selected(self) -> str | None:
        option_list = self.option_list
        if option_list.highlighted is None:
            return None
        option = option_list.get_option_at_index(option_list.highlighted)
        return str(option.prompt)


class TodoPanel(Vertical):
    """Panel lateral de tareas personales (Ctrl+T)."""

    def compose(self) -> ComposeResult:
        yield Static("[b]Tareas[/b]", classes="todo-header")
        yield Vertical(id="todo-list")

    def update(self, items: list[TodoItem]) -> None:
        container = self.query_one("#todo-list", Vertical)
        container.remove_children()
        if not items:
            container.mount(Static("Sin tareas", classes="todo-empty"))
            return
        for item in items:
            style = {
                TodoStatus.ACTIVE: "todo-active",
                TodoStatus.DONE: "todo-done",
                TodoStatus.FAILED: "todo-failed",
                TodoStatus.PENDING: "todo-pending",
            }.get(item.status, "todo-pending")
            icon = {
                TodoStatus.ACTIVE: "▶",
                TodoStatus.DONE: "✓",
                TodoStatus.FAILED: "✗",
                TodoStatus.PENDING: "○",
            }.get(item.status, "○")
            container.mount(Static(f"{icon} {item.text}", classes=f"todo-item {style}"))


class ConfirmationWidget(Vertical):
    """Widget interactivo para aceptar o rechazar una confirmación pendiente."""

    def __init__(
        self, confirmation: Any, app_ref: MorgenTextualApp, *, classes: str = ""
    ) -> None:
        super().__init__(classes=classes)
        self.confirmation = confirmation
        self._app_ref = app_ref

    def compose(self) -> ComposeResult:
        with Horizontal(classes="confirmation-row"):
            yield Button("✓ Aceptar", id="confirm-accept", variant="success")
            yield Button("✗ Rechazar", id="confirm-deny", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        command = "/accept" if event.button.id == "confirm-accept" else "/deny"
        self._app_ref.run_worker(
            execute_command(self._app_ref._command_context, command, "")
        )
        self.remove()


class BreadcrumbHeader(Horizontal):
    """Header con breadcrumb clickeable para navegar rápidamente."""

    def compose(self) -> ComposeResult:
        yield Static(f"[b]MORGENSTERN[/b] [dim]v{__version__}[/dim]", id="header-brand")
        yield Horizontal(id="header-breadcrumb")

    def update(self, segments: list[tuple[str, str]]) -> None:
        """Recarga los segmentos del breadcrumb.

        Cada segmento es (label, action_id) donde action_id puede ser
        'project', 'node', 'chat' o 'model'.
        """
        container = self.query_one("#header-breadcrumb", Horizontal)
        container.remove_children()
        for label, action_id in segments:
            btn = Button(label, classes="breadcrumb-segment")
            btn.action_id = action_id  # type: ignore[attr-defined]
            container.mount(btn)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        app = cast("MorgenTextualApp", self.app)
        action_id = getattr(event.button, "action_id", "")
        action_map = {
            "project": app.action_show_project_picker,
            "node": app.action_show_node_picker,
            "chat": app.action_show_chat_picker,
            "model": app.action_show_model_picker,
        }
        action = action_map.get(action_id)
        if action is not None:
            action()


class SearchBar(Horizontal):
    """Barra de búsqueda flotante para filtrar el historial de chat."""

    def compose(self) -> ComposeResult:
        yield Input(placeholder="Search history...", id="search-input")
        yield Button("×", id="search-close")


class MorgenTextualApp(App[None]):
    """TUI conversacional full-screen estilo Kimi Code / Claude Code."""

    CSS = """
    Screen { layout: horizontal; background: $background; }
    #header { height: 1; layout: horizontal; background: $surface; }
    #header-brand { width: auto; color: $primary; padding: 0 1; }
    #header-breadcrumb { width: 1fr; layout: horizontal; }
    .breadcrumb-segment { width: auto; min-width: 5; height: 1; padding: 0 1; }
    #main { width: 1fr; layout: vertical; }
    #chat { height: 1fr; background: $background; border: solid $surface; padding: 0 1; }
    #chat > Vertical { height: auto; }
    #jump-bottom {
        height: 1; min-height: 1; width: 100%; display: none;
        background: $primary-darken-2; color: $text; border: none;
    }
    #jump-bottom:hover { background: $primary; }
    #working { height: auto; display: none; border-top: solid $primary-lighten-2; padding: 0 1; }
    #working.visible { display: block; }
    .working-row { height: auto; layout: horizontal; }
    #mode-badge { width: auto; padding: 0 1; }
    #step-text { width: 1fr; content-align-vertical: middle; }
    #tool-badge { width: auto; padding: 0 1; }
    #completer { height: auto; max-height: 10; display: none; background: $surface; }
    #completer.visible { display: block; }
    #search-bar { height: auto; display: none; padding: 0 1; background: $surface; }
    #search-bar.visible { display: block; }
    #search-input { width: 1fr; }
    #search-close { width: auto; }
    #predictor { height: auto; display: none; color: $text-muted; padding: 0 1; }
    #predictor.visible { display: block; }
    #input {
        height: auto; max-height: 8; min-height: 3;
        background: $surface; border-top: solid $primary; padding: 0 1;
    }
    #input:focus { border: double $primary; }
    #status { height: 1; background: $surface; color: $text; padding: 0 1; }
    #todo-panel { width: 30; display: none; border-left: solid $primary; background: $surface; }
    #todo-panel.visible { display: block; }
    .user-msg {
        margin: 0 2 0 8; padding: 0 1;
        background: $surface-lighten-1; border-left: thick $success;
    }
    .assistant-msg {
        margin: 0 8 0 2; padding: 0 1;
        background: $surface; border-left: thick $accent;
    }
    .system-msg { margin: 0 4 0 4; color: $text-muted; }
    .tool-msg { margin: 0 10 0 10; color: $text-muted; }
    .assistant-header { height: auto; }
    .assistant-spacer { width: 1fr; }
    .copy-button { width: auto; height: 1; min-height: 1; border: none; }
    .thinking-badge { width: auto; height: 1; color: $warning; content-align-vertical: middle; }
    .thinking-body { padding: 0 1; color: $warning; background: $surface-darken-1; }
    Collapsible { background: transparent; border: none; }
    .confirmation-row { height: auto; layout: horizontal; }
    .confirmation-row Button { width: 1fr; }
    .todo-header { height: 1; padding: 0 1; text-style: bold; }
    .todo-item { height: auto; padding: 0 1; }
    .todo-active { color: #22c55e; }
    .todo-done { color: #64748b; text-style: strike; }
    .todo-failed { color: #ef4444; }
    .picker {
        layer: popup; dock: top; height: auto; max-height: 18; width: 100%;
        display: none; background: $surface-darken-1; border: solid $primary;
        padding: 0 1;
    }
    .picker.visible { display: block; }
    .picker-header { height: 1; text-style: bold; padding: 0 1; }
    .picker-body { height: auto; layout: horizontal; }
    #picker-options { width: 2fr; height: auto; max-height: 10; }
    #picker-preview { width: 1fr; height: auto; max-height: 10; color: $text-muted; }
    .picker-actions { height: auto; layout: horizontal; }
    .picker-actions Button { width: 1fr; }
    """

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit"),
        Binding("escape", "cancel_generation", "Cancel"),
        Binding("ctrl+t", "toggle_todo", "Tasks"),
        Binding("ctrl+l", "clear_chat", "Clear"),
        Binding("ctrl+o", "focus_input", "Input"),
        Binding("ctrl+p", "show_project_picker", "Projects"),
        Binding("ctrl+n", "show_node_picker", "Nodes"),
        Binding("ctrl+m", "show_model_picker", "Model"),
        Binding("ctrl+h", "show_chat_picker", "Chats"),
        Binding("ctrl+shift+n", "new_chat", "New chat"),
        Binding("ctrl+shift+p", "new_project_prompt", "New project"),
        Binding("ctrl+s", "quick_save", "Save"),
        Binding("ctrl+e", "quick_export", "Export"),
        Binding("ctrl+b", "quick_build", "Build"),
        Binding("ctrl+f", "show_search", "Search"),
        Binding("ctrl+u", "chat_page_up", "Chat ↑"),
        Binding("ctrl+d", "chat_page_down", "Chat ↓"),
    ]

    mode: reactive[str] = reactive("CHAT")
    busy: reactive[bool] = reactive(False)

    def __init__(
        self,
        *,
        llm_provider: str | None = None,
        llm_model: str | None = None,
    ) -> None:
        super().__init__()
        self._llm_provider = llm_provider
        self._llm_model = llm_model
        self._agent_task: asyncio.Task[None] | None = None
        self.session = ConversationalSession(
            llm_provider=llm_provider,
            llm_model=llm_model,
        )
        self.renderer = Renderer()
        self.agent_controller = AgentController(self.session, self.renderer)
        self.callbacks = UseCaseCallbacks(
            log=self._on_log,
            phase=self._on_phase,
            ok=self._on_ok,
            fail=self._on_fail,
        )
        self._command_context = CommandContext(
            session=self.session,
            renderer=self.renderer,
            console=self.renderer.console,
            callbacks=self.callbacks,
            display_hook=self._display_hook,
            open_project_picker=self.action_show_project_picker,
            open_node_picker=self.action_show_node_picker,
            open_model_picker=self.action_show_model_picker,
            open_chat_picker=self.action_show_chat_picker,
        )

    def compose(self) -> ComposeResult:
        with Vertical(id="main"):
            yield BreadcrumbHeader(id="header")
            yield SearchBar(id="search-bar")
            yield PickerModal[str](
                "Projects",
                placeholder="Filter projects...",
                id="project-picker",
                classes="picker",
                show_create=True,
                on_select=self._on_project_selected,
                on_create=self._on_project_create,
                on_close=self._return_focus_to_input,
            )
            yield PickerModal[tuple[str, ...]](
                "Nodes",
                placeholder="Filter nodes...",
                id="node-picker",
                classes="picker",
                on_select=self._on_node_selected,
                on_close=self._return_focus_to_input,
            )
            yield PickerModal[tuple[str, str]](
                "Models",
                placeholder="Filter models...",
                id="model-picker",
                classes="picker",
                on_select=self._on_model_selected,
                on_close=self._return_focus_to_input,
            )
            yield PickerModal[str](
                "Chats",
                placeholder="Filter chats...",
                id="chat-picker",
                classes="picker",
                show_create=True,
                show_delete=True,
                on_select=self._on_chat_selected,
                on_create=self._on_chat_create,
                on_delete=self._on_chat_delete,
                on_close=self._return_focus_to_input,
            )
            yield ChatPane(id="chat")
            yield Button("↓ Nuevos mensajes", id="jump-bottom")
            yield WorkingPanel(id="working")
            yield SlashCompleter(id="completer")
            yield Static("", id="predictor")
            yield SnippetTextArea(
                id="input",
                classes="input",
                placeholder=(
                    "Enter sends · Shift+Enter new line · / for commands · Ctrl+P/N/M/H"
                ),
            )
            yield StatusBar(id="status")
        yield TodoPanel(id="todo-panel")

    def on_mount(self) -> None:
        self.title = "MORGENSTERN"
        self.sub_title = f"Conversational CLI v{__version__}"
        self.register_theme(self._build_textual_theme())
        self.theme = "morgenstern"
        self.header = self.query_one("#header", BreadcrumbHeader)
        self.chat = self.query_one("#chat", ChatPane)
        self.working = self.query_one("#working", WorkingPanel)
        self.completer = self.query_one("#completer", SlashCompleter)
        self.project_picker = self.query_one("#project-picker", PickerModal)
        self.node_picker = self.query_one("#node-picker", PickerModal)
        self.model_picker = self.query_one("#model-picker", PickerModal)
        self.chat_picker = self.query_one("#chat-picker", PickerModal)
        self.search_bar = self.query_one("#search-bar", SearchBar)
        self.search_input = self.query_one("#search-input", Input)
        self.predictor = self.query_one("#predictor", Static)
        self.input_box = self.query_one("#input", SnippetTextArea)
        self.input_box.show_line_numbers = False
        self.input_box.soft_wrap = True
        self.input_box.cursor_blink = True
        self.input_box.tab_behavior = "indent"
        self.status = self.query_one("#status", StatusBar)
        self.todo_panel = self.query_one("#todo-panel", TodoPanel)
        self.renderer.display_hook = self._display_hook
        self.renderer.print_thinking = lambda: nullcontext()  # type: ignore[method-assign]
        self._update_status()
        self._render_welcome()
        self._render_history()
        self._populate_project_picker()
        self._populate_model_picker()
        self.input_box.focus()

    def action_toggle_todo(self) -> None:
        """Muestra u oculta el panel de tareas."""
        self.todo_panel.update(self.session.todo_items)
        current = self.todo_panel.styles.display
        self.todo_panel.styles.display = "none" if current == "block" else "block"
        self.input_box.focus()

    def action_clear_chat(self) -> None:
        """Limpia el historial visible."""
        self.session.store.clear()
        self.chat.remove_children()
        self.input_box.focus()

    def action_focus_input(self) -> None:
        """Devuelve el foco al input."""
        self.input_box.focus()

    @staticmethod
    def _build_textual_theme() -> TextualTheme:
        """Construye el tema de Textual a partir de la paleta ``THEME`` actual.

        Permite que las variables CSS de la app (``$surface``, ``$primary``…)
        sigan los colores del tema conversacional y puedan regenerarse en
        runtime vía :meth:`refresh_theme`.
        """
        palette = theme_mod.THEME
        current_theme = getattr(theme_mod, "current_theme", None)
        dark = current_theme() != "claro" if callable(current_theme) else True
        return TextualTheme(
            name="morgenstern",
            primary=palette.primary,
            foreground=palette.text,
            background=palette.background,
            surface=palette.surface,
            panel=palette.surface,
            boost=palette.surface,
            warning=palette.thinking_color,
            error=palette.error_color,
            success=palette.active_color,
            accent=palette.assistant_color,
            dark=dark,
        )

    def refresh_theme(self) -> None:
        """Regenera los estilos de la app tras un cambio de tema.

        Integra con ``theme.apply_to_app(app)`` si la API existe (definida en
        ``theme.py``); a continuación re-registra y reactiva el tema de
        Textual derivado de ``THEME`` y refresca el CSS, de modo que las
        variables hardcodeadas de la clase (``$surface``, ``$primary``…)
        también se actualicen en runtime. Nunca propaga excepciones: solo
        las registra.
        """
        apply_to_app = getattr(theme_mod, "apply_to_app", None)
        if callable(apply_to_app):
            try:
                apply_to_app(self)
            except Exception:
                logger.exception("theme.apply_to_app falló al aplicar el tema")
        try:
            # ``apply_to_app`` puede haber cambiado ``app.theme`` al tema base
            # de Textual; re-registramos y reactivamos el tema propio, que
            # lleva los colores exactos de ``THEME``.
            self.register_theme(self._build_textual_theme())
            self.theme = "morgenstern"
            # ``refresh_css`` recalcula las variables desde ``current_theme``
            # aunque el nombre del tema no haya cambiado.
            self.refresh_css(animate=False)
        except Exception:
            logger.exception("No se pudo regenerar el CSS de Textual con el nuevo tema")
        if self._is_mounted:
            try:
                self.working.set_mode(self.mode)
                self._update_status()
            except Exception:
                logger.exception("No se pudieron refrescar los widgets tras el cambio de tema")

    def _persist_chat_on_exit(self) -> None:
        """Persiste el chat antes de salir, sin bloquear el cierre si falla."""
        save = getattr(self.session, "save_chat", None)
        if not callable(save):
            save = getattr(self.session, "_auto_save_chat", None)
        if not callable(save):
            logger.warning("La sesión no expone save_chat ni _auto_save_chat")
            return
        try:
            save()
        except Exception:
            logger.exception("No se pudo guardar el chat al salir")

    async def action_quit(self) -> None:
        """Guarda el chat y cierra la aplicación (Ctrl+C)."""
        self._persist_chat_on_exit()
        await super().action_quit()

    def on_unmount(self) -> None:
        """Hook de desmontaje: última oportunidad de persistir el chat."""
        self._persist_chat_on_exit()

    def action_cancel_generation(self) -> None:
        """Cancela la generación del agente en curso (Escape).

        Si no hay generación activa, Escape mantiene su comportamiento
        habitual (cerrar pickers/autocompletado, gestionado en ``on_key``).
        """
        task = self._agent_task
        if self.busy and task is not None and not task.done():
            task.cancel()
            self.notify("Generación cancelada", severity="warning")

    def _populate_project_picker(self) -> None:
        """Carga la lista de proyectos en el picker."""
        from herramientas.services.application_service import ApplicationService

        proyectos = ApplicationService.listar_proyectos()
        items = [PickerItem(label=p.name, value=p.name) for p in proyectos]
        self.project_picker.update_items(items)

    def _populate_node_picker(self) -> None:
        """Carga los nodos hoja del proyecto activo en el picker."""
        from herramientas.paths import iter_niveles_hoja_con_slugs

        proyecto = self.session.project
        if not proyecto:
            self.node_picker.update_items([])
            return
        try:
            hojas = list(iter_niveles_hoja_con_slugs(proyecto))
        except Exception as exc:
            logger.warning("No se pudieron listar nodos: %s", exc)
            self.node_picker.update_items([])
            return
        items = [
            PickerItem(label="/".join(slugs), value=tuple(slugs))
            for _ruta, slugs in hojas
        ]
        self.node_picker.update_items(items)

    def _populate_model_picker(self) -> None:
        """Carga proveedores y modelos conocidos en el picker."""
        items: list[PickerItem[tuple[str, str]]] = []
        for prov, models in MODELOS_POR_PROVEEDOR.items():
            for model in models:
                items.append(PickerItem(label=f"{prov} / {model}", value=(prov, model)))
        self.model_picker.update_items(items)

    def _populate_chat_picker(self) -> None:
        """Carga las sesiones de chat del nodo hoja activo en el picker."""
        try:
            sesiones = self.session.list_chat_sessions()
        except Exception as exc:
            logger.warning("No se pudieron listar chats: %s", exc)
            sesiones = []
        items = [PickerItem(label=s, value=s) for s in sesiones]
        self.chat_picker.update_items(items)

    def _hide_all_pickers(self) -> None:
        """Oculta todos los pickers visuales."""
        self.project_picker.styles.display = "none"
        self.node_picker.styles.display = "none"
        self.model_picker.styles.display = "none"
        self.chat_picker.styles.display = "none"

    def _return_focus_to_input(self) -> None:
        """Devuelve el foco al input principal tras cerrar un picker."""
        if self._is_mounted and hasattr(self, "input_box"):
            self.input_box.focus()

    def _any_picker_visible(self) -> bool:
        """Indica si algún picker está visible."""
        return any(
            picker.styles.display == "block"
            for picker in (
                self.project_picker,
                self.node_picker,
                self.model_picker,
                self.chat_picker,
            )
        )

    def _show_picker(self, picker: PickerModal[Any]) -> None:
        """Muestra un picker concreto y oculta los demás."""
        self._hide_all_pickers()
        picker.reset()
        picker.show()

    def action_show_project_picker(self) -> None:
        """Muestra el selector de proyectos."""
        self._populate_project_picker()
        self._show_picker(self.project_picker)

    def action_show_node_picker(self) -> None:
        """Muestra el selector de nodos del proyecto activo."""
        self._populate_node_picker()
        self._show_picker(self.node_picker)

    def action_show_model_picker(self) -> None:
        """Muestra el selector de modelos."""
        self._populate_model_picker()
        self._show_picker(self.model_picker)

    def action_show_chat_picker(self) -> None:
        """Muestra el selector de chats."""
        self._populate_chat_picker()
        self._show_picker(self.chat_picker)

    def action_new_chat(self) -> None:
        """Crea una nueva sesión de chat vacía."""
        if not self.session.is_leaf:
            self.notify(
                "Selecciona un nodo hoja antes de crear un chat.", severity="warning"
            )
            return
        nombre = self.session.new_chat_session()
        self._refresh_chat_view()
        self._update_status()
        self.notify(f"Nuevo chat: {nombre}", severity="information")

    def action_new_project_prompt(self) -> None:
        """Prepara el input para crear un nuevo proyecto."""
        self.input_box.text = "/create project "
        self.input_box.focus()
        self.input_box.move_cursor((0, len(self.input_box.text)))

    def _on_project_selected(self, proyecto: str) -> None:
        """Cambia al proyecto seleccionado."""
        self._hide_all_pickers()
        try:
            self.session.set_active_project(proyecto)
            self._refresh_chat_view()
            self._update_status()
            self.notify(f"Proyecto activo: {proyecto}", severity="information")
        except Exception as exc:
            self._on_fail(str(exc))
        self.input_box.focus()

    def _on_node_selected(self, slugs: tuple[str, ...]) -> None:
        """Cambia al nodo seleccionado."""
        self._hide_all_pickers()
        try:
            self.session.set_active_node(slugs)
            self._refresh_chat_view()
            self._update_status()
            self.notify(
                f"Nodo activo: {'/'.join(slugs) or '(raíz)'}", severity="information"
            )
        except Exception as exc:
            self._on_fail(str(exc))
        self.input_box.focus()

    def _on_model_selected(self, selection: tuple[str, str]) -> None:
        """Cambia al modelo seleccionado."""
        self._hide_all_pickers()
        prov, model = selection
        self.session.change_llm(prov, model)
        self._update_status()
        self.chat.add(
            self.renderer.render_message("system", f"Modelo cambiado a {prov} / {model}"),
            classes="system-msg",
        )
        self.input_box.focus()

    def _on_chat_selected(self, sesion: str) -> None:
        """Cambia a la sesión de chat seleccionada."""
        self._hide_all_pickers()
        try:
            self.session.switch_chat_session(sesion)
            self._refresh_chat_view()
            self._update_status()
            self.notify(f"Chat activo: {sesion}", severity="information")
        except Exception as exc:
            self._on_fail(str(exc))
        self.input_box.focus()

    def _on_chat_create(self) -> None:
        """Crea un chat nuevo desde el picker."""
        self._hide_all_pickers()
        self.action_new_chat()
        self.input_box.focus()

    def _on_project_create(self) -> None:
        """Prepara el input para crear un nuevo proyecto desde el picker."""
        self._hide_all_pickers()
        self.action_new_project_prompt()
        self.input_box.focus()

    def _on_chat_delete(self, sesion: str) -> None:
        """Elimina la sesión de chat seleccionada."""
        try:
            self.session.delete_chat_session(sesion)
            self._populate_chat_picker()
            self.chat_picker.show()
            self._refresh_chat_view()
            self._update_status()
            self.notify(f"Chat eliminado: {sesion}", severity="information")
        except Exception as exc:
            self._on_fail(str(exc))

    async def action_quick_save(self) -> None:
        """Guarda el chat actual."""
        await execute_command(self._command_context, "/save", "")

    async def action_quick_export(self) -> None:
        """Exporta el nodo activo o el proyecto."""
        await execute_command(self._command_context, "/export", "")

    async def action_quick_build(self) -> None:
        """Genera un borrador del nivel hoja activo."""
        await execute_command(self._command_context, "/build", "")

    def action_show_search(self) -> None:
        """Muestra la barra de búsqueda."""
        self.search_bar.styles.display = "block"
        self.search_input.focus()

    def action_hide_search(self) -> None:
        """Oculta la barra de búsqueda y restaura todos los mensajes."""
        self.search_bar.styles.display = "none"
        self.search_input.value = ""
        self._apply_search_filter("")
        self.input_box.focus()

    def _apply_search_filter(self, query: str) -> None:
        """Muestra u oculta mensajes del chat según la búsqueda."""
        query_lower = query.lower()
        for child in self.chat.children:
            text = ""
            if isinstance(child, Static):
                text = str(getattr(child, "renderable", "")).lower()
            elif hasattr(child, "copy_text"):
                text = str(getattr(child, "copy_text", "")).lower()
            match = query_lower in text if query_lower else True
            child.styles.display = "block" if match else "none"

    def on_input_changed(self, event: Input.Changed) -> None:
        """Aplica el filtro de búsqueda mientras se escribe."""
        if event.input.id == "search-input":
            self._apply_search_filter(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Cierra la barra de búsqueda o salta al fondo del chat."""
        if event.button.id == "search-close":
            self.action_hide_search()
        elif event.button.id == "jump-bottom":
            self.chat.jump_to_bottom()
            self.input_box.focus()

    def action_chat_page_up(self) -> None:
        """Sube una página en el chat (Ctrl+U), útil con el input enfocado."""
        self.chat.scroll_page_up(animate=False)

    def action_chat_page_down(self) -> None:
        """Baja una página en el chat (Ctrl+D), útil con el input enfocado."""
        self.chat.scroll_page_down(animate=False)

    def _handle_picker_key(self, event: Key) -> bool:
        """Devuelve True si el evento fue consumido por algún picker visible.

        La navegación por flechas/Enter se maneja dentro de ``PickerInput``;
        aquí solo cerramos el picker con Escape cuando el foco no está en el
        input (por ejemplo, tras hacer click en la lista).
        """
        if not self._any_picker_visible():
            return False
        if event.key == "escape":
            self._hide_all_pickers()
            self.input_box.focus()
            event.stop()
            event.prevent_default()
            return True
        return False

    def _refresh_chat_view(self) -> None:
        """Recarga el chat visible desde el store de la sesión."""
        self.chat.remove_children()
        for item in self.session.store:
            renderable = self.renderer.render_item(item)
            if renderable is not None:
                self.chat.add(renderable, classes=self._class_for(item))

    def watch_mode(self, mode: str) -> None:
        if not self._is_mounted:
            return
        self.working.set_mode(mode)
        self._update_status()

    def watch_busy(self, busy: bool) -> None:
        if not self._is_mounted:
            return
        self.input_box.disabled = busy
        self.working.styles.display = "block" if busy else "none"
        if not busy:
            self.mode = "CHAT"
            self.working.set_step("")
            self.working.set_tool("")
            self.input_box.focus()

    def _display_hook(self, renderable: ChatRenderable, classes: str) -> None:
        if not self._is_mounted:
            return
        self.chat.add(renderable, classes=classes)

    def _render_welcome(self) -> None:
        color = theme_mod.THEME.assistant_color
        banner = Align.center(
            Panel(
                f"[bold {color}]MORGENSTERN[/bold {color}] [dim]v{__version__}[/dim]\n"
                "CLI conversacional de producción literaria\n\n"
                "[dim]Enter envía · Shift+Enter nueva línea · / comandos ([/dim]"
                "[bold]/help[/bold][dim]) · Esc cancela\n"
                "Ctrl+T tareas · Ctrl+P/N/M/H selectores · Ctrl+L limpiar · "
                "Ctrl+U/D scroll del chat[/dim]",
                border_style=color,
            )
        )
        self.chat.add(banner, classes="system-msg")

    def _render_history(self) -> None:
        for item in self.session.store:
            renderable = self.renderer.render_item(item)
            if renderable is not None:
                self.chat.add(renderable, classes=self._class_for(item))

    def _class_for(self, item: Any) -> str:
        if isinstance(item, ToolCallMessage):
            return "tool-msg"
        if isinstance(item, Message):
            return {
                "user": "user-msg",
                "assistant": "assistant-msg",
                "system": "system-msg",
                "tool": "tool-msg",
            }.get(item.role, "system-msg")
        return "system-msg"

    def _update_status(self, message: str | None = None) -> None:
        if not self._is_mounted:
            return
        if message is not None:
            self.status.status_text = message
            return
        parts: list[str] = []
        parts.append(f"mode:[bold]{self.mode}[/bold]")
        if self.session.project:
            parts.append(f"project:[bold]{self.session.project}[/bold]")
            if self.session.slugs:
                parts.append(f"node:{ '/'.join(self.session.slugs)}")
            chat = self.session.morgen_session.chat_session
            parts.append(f"chat:[bold]{chat}[/bold]")
        else:
            parts.append("project:[bold]GLOBAL[/bold]")
        llm = self.session.llm_client
        prov = getattr(llm, "proveedor", "?") if llm else "?"
        model = getattr(llm, "model", "?") if llm else "?"
        parts.append(f"model:{prov}/{model}")
        if self.session.goal:
            parts.append(f"goal:{self.session.goal[:30]}")
        if self.session.auto_mode:
            parts.append("[bold green]AUTO[/bold green]")
        enabled, provider = fallback_status()
        if enabled:
            parts.append(f"[bold {theme_mod.THEME.thinking_color}]FALLBACK:{provider}[/]")
        self.status.status_text = "  ".join(parts)
        self._update_breadcrumb()

    def _update_breadcrumb(self) -> None:
        """Actualiza el breadcrumb del header con los contextos activos."""
        if not self._is_mounted:
            return
        segments: list[tuple[str, str]] = []
        if self.session.project:
            segments.append((self.session.project, "project"))
            node_label = "/".join(self.session.slugs) if self.session.slugs else "raíz"
            segments.append((node_label, "node"))
            if self.session.is_leaf:
                segments.append((self.session.morgen_session.chat_session, "chat"))
        else:
            segments.append(("GLOBAL", "project"))
        llm = self.session.llm_client
        model_label = getattr(llm, "model", "?") if llm else "?"
        segments.append((model_label, "model"))
        self.header.update(segments)

    async def on_submit(self, _event: Submit) -> None:
        """El input ha pedido enviar el mensaje."""
        await self.action_submit_input()

    async def action_submit_input(self) -> None:
        raw_text = self.input_box.text
        text = self.input_box.expand_snippets(raw_text).strip()
        self.input_box.text = ""
        self.input_box.clear_snippets()
        self._hide_completer()
        self.predictor.update("")
        self.predictor.styles.display = "none"
        if not text:
            return

        is_command, command, args, attachments = parse_input(text)
        if is_command:
            self.session.store.add_system(f"> {text}")
            self.chat.add(Text(f"> {text}", style="dim"), classes="system-msg")

            # Comandos de navegación sin argumentos abren su picker modal
            # directamente, sin bloquear el input con busy=True.
            nav_pickers: dict[str, Callable[[], None]] = {
                "/project": self.action_show_project_picker,
                "/node": self.action_show_node_picker,
                "/chat": self.action_show_chat_picker,
                "/model": self.action_show_model_picker,
            }
            if command in nav_pickers and not args.strip():
                nav_pickers[command]()
                return

            mode = "TOOL" if command in ("/build", "/export") else "CHAT"
            if command == "/autopilot":
                mode = "AUTO"
            self.mode = mode
            self.busy = True
            try:
                await execute_command(self._command_context, command, args)
            except SystemExit:
                self.exit()
            finally:
                self.busy = False
                self.todo_panel.update(self.session.todo_items)
            return

        timestamp = datetime.now().strftime("%H:%M")
        self.session.store.add_user(text)
        self.chat.add(
            self.renderer.render_message("user", text, timestamp=timestamp),
            classes="user-msg",
        )
        self.mode = "THINKING"
        self.busy = True
        start_len = len(self.session.store)
        self._agent_task = asyncio.create_task(self._run_agent(text, attachments, start_len))

    async def _run_agent(
        self, user_text: str, attachments: list[str], start_len: int
    ) -> None:
        streaming_widget = StreamingMessage()
        self.chat.add(streaming_widget, classes="assistant-msg")

        async def on_token(content: str, thinking: str) -> None:
            if not self._is_mounted:
                return
            streaming_widget.update_text(content, thinking)
            self.chat.content_grew()

        try:
            result = await self.agent_controller.run(
                user_text, attachments=attachments, on_token=on_token
            )
        except asyncio.CancelledError:
            # Cancelación del usuario (Escape): no es un error del agente.
            logger.info("Generación cancelada por el usuario")
            if self._is_mounted:
                aviso = "⚠ Generación cancelada por el usuario."
                self.session.store.add_system(aviso)
                self.chat.add(
                    self.renderer.render_message("system", aviso), classes="system-msg"
                )
            return
        except Exception as exc:
            self._on_fail(str(exc))
            return
        finally:
            if self._is_mounted:
                self.busy = False

        if not self._is_mounted:
            return

        # ``AgentController.run`` ya digiere el resultado (tool calls y
        # confirmaciones) en todos sus caminos; no repetirlo aquí.
        for item in list(self.session.store)[start_len:]:
            renderable = self.renderer.render_item(item)
            if renderable is not None:
                self.chat.add(renderable, classes=self._class_for(item))

        final_text = result.texto or ""
        pensamientos = getattr(result, "pensamientos", None) or []
        pensamiento = "\n\n".join(p for p in pensamientos if p)
        streaming_widget.finalize(final_text, pensamiento)
        stored_text = fusionar_pensamiento(final_text, pensamiento)
        if stored_text:
            self.session.store.add_assistant(stored_text)
        self._render_cost(result.cost if result else None)
        if self.session.store.pending_confirmations:
            confirmation = self.session.store.pending_confirmations[0]
            self.chat.add(
                self.renderer.render_confirmation(confirmation),
                classes="system-msg",
            )
            self.chat.add(
                ConfirmationWidget(confirmation, self), classes="system-msg"
            )

    def _render_cost(self, cost: Any) -> None:
        if cost is None or not self._is_mounted:
            return
        self.chat.add(self.renderer.render_cost_bar(cost), classes="system-msg")

    def _on_log(self, text: str) -> None:
        self.session.store.add_system(text)
        if self._is_mounted:
            self.chat.add(self.renderer.render_message("system", text), classes="system-msg")

    def _on_phase(self, current: int, total: int, text: str) -> None:
        msg = f"[{current}/{total}] {text}"
        self.session.store.add_system(msg)
        if not self._is_mounted:
            return
        self.working.set_step(text)
        self.chat.add(self.renderer.render_message("system", msg), classes="system-msg")

    def _on_ok(self, text: str) -> None:
        self.session.store.add_system(text)
        if self._is_mounted:
            self.chat.add(self.renderer.render_message("system", text), classes="system-msg")
            self.notify(text, severity="information", timeout=3)

    def _on_fail(self, text: str) -> None:
        self.session.store.add_system(text)
        if self._is_mounted:
            self.chat.add(self.renderer.render_message("error", text), classes="system-msg")
            self.notify(text, severity="error", timeout=5)

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        """Actualiza el autocompletador y el predictor mientras se escribe."""
        del event
        self._update_completer(self.input_box.text)
        self._update_predictor(self.input_box.text)

    def _update_completer(self, text: str) -> None:
        first_line = text.splitlines()[0] if text else ""
        if not first_line.startswith("/"):
            self._hide_completer()
            return
        prefix = first_line[1:]
        matches = [cmd for cmd in COMMANDS if cmd.startswith("/" + prefix)]
        if not matches:
            self._hide_completer()
            return
        self.completer.update(matches)
        self.completer.styles.display = "block"

    def _update_predictor(self, text: str) -> None:
        """Muestra una sugerencia inline simple basada en prefijo."""
        first_line = text.splitlines()[0] if text else ""
        if not first_line.startswith("/") or len(first_line) < 2:
            self.predictor.update("")
            self.predictor.styles.display = "none"
            return
        prefix = first_line[1:]
        matches = [cmd for cmd in COMMANDS if cmd.startswith("/" + prefix) and cmd != "/" + prefix]
        if matches:
            self.predictor.update(f"suggestion: {matches[0]}")
            self.predictor.styles.display = "block"
        else:
            self.predictor.update("")
            self.predictor.styles.display = "none"

    def _hide_completer(self) -> None:
        self.completer.styles.display = "none"

    def _accept_completion(self) -> None:
        selected = self.completer.selected
        if selected is None:
            selected = COMMANDS[0] if COMMANDS else ""
        self.input_box.text = selected + " "
        self.input_box.move_cursor((0, len(self.input_box.text)))
        self._hide_completer()
        self.predictor.update("")
        self.predictor.styles.display = "none"
        self.input_box.focus()

    def _handle_completer_key(self, event: Key) -> bool:
        """Devuelve True si el evento fue consumido por el autocompletador."""
        if self.completer.styles.display == "none":
            return False
        key = event.key
        if key == "escape":
            self._hide_completer()
            event.stop()
            event.prevent_default()
            return True
        if key in ("tab", "enter"):
            selected = self.completer.selected
            if selected is None:
                selected = COMMANDS[0] if COMMANDS else ""
            current = self.input_box.text.strip()
            # Si el usuario ya escribió el comando exacto, Enter ejecuta en lugar
            # de aceptar una sugerencia y dejar un espacio fantasma.
            if current == selected and key == "enter":
                self._hide_completer()
                self.predictor.update("")
                self.predictor.styles.display = "none"
                return False
            self._accept_completion()
            event.stop()
            event.prevent_default()
            return True
        if key == "up":
            self.completer.option_list.action_cursor_up()
            event.stop()
            event.prevent_default()
            return True
        if key == "down":
            self.completer.option_list.action_cursor_down()
            event.stop()
            event.prevent_default()
            return True
        return False

    def on_key(self, event: Key) -> None:
        """Intercepta navegación de popups antes de que llegue al input."""
        if self._handle_picker_key(event):
            return
        if self._handle_completer_key(event):
            return
