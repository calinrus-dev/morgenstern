"""Renderizado Rich y widgets Textual para el CLI conversacional de MORGENSTERN."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from rich.console import Console, Group, RenderableType
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.timer import Timer
from textual.widgets import Button, Collapsible, Static

from herramientas.conversational_cli.clipboard import copy_to_clipboard
from herramientas.conversational_cli.message_store import (
    Confirmation,
    Message,
    ToolCallMessage,
)
from herramientas.conversational_cli.theme import THEME
from herramientas.services import CostSnapshot

_copy_id_counter = 0


def _next_copy_id() -> str:
    global _copy_id_counter
    _copy_id_counter += 1
    return f"copy-{_copy_id_counter}"


class AssistantMessageWidget(Vertical):
    """Mensaje del asistente con pensamiento plegable, cuerpo principal y copiar."""

    def __init__(
        self,
        content: RenderableType,
        thinking: str | None,
        copy_text: str,
        *,
        timestamp: str | None = None,
        classes: str = "assistant-msg",
    ) -> None:
        super().__init__(classes=classes)
        self.copy_text = copy_text
        self.copy_id = _next_copy_id()
        self._content = content
        self._thinking = thinking
        self._timestamp = timestamp

    def compose(self) -> ComposeResult:
        with Horizontal(classes="assistant-header"):
            if self._thinking:
                yield Static("🧠 thinking", classes="thinking-badge")
            yield Static("", classes="assistant-spacer")
            yield Button("📋", id=self.copy_id, classes="copy-button")
        if self._thinking:
            yield Collapsible(
                Static(
                    Text(self._thinking, style=f"italic {THEME.thinking_color}"),
                    classes="thinking-body",
                ),
                title=THEME.thinking_label,
                collapsed=True,
            )
        title = f"MORGENSTERN {self._timestamp or ''}".strip()
        yield Static(
            Panel(
                self._content,
                title=title,
                title_align="left",
                border_style=THEME.assistant_color,
            )
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Copia el contenido del mensaje al portapapeles."""
        if event.button.id == self.copy_id:
            if copy_to_clipboard(self.copy_text):
                event.button.label = "✓"
            else:
                event.button.label = "✗"


class ToolCallWidget(Collapsible):
    """Widget plegable para una llamada a herramienta con badge de estado."""

    def __init__(self, tool: ToolCallMessage, renderer: Renderer, *, classes: str = "") -> None:
        self.tool = tool
        title = renderer._tool_title(tool)
        children: list[Static] = [Static(renderer._tool_args_renderable(tool))]
        if tool.result:
            children.append(Static(renderer._tool_result_renderable(tool)))
        super().__init__(Vertical(*children), title=title, classes=classes)  # type: ignore[arg-type]


def fusionar_pensamiento(texto: str, pensamiento: str) -> str:
    """Inserta el bloque ``<think>`` en el texto final del asistente.

    El pensamiento viaja aparte en ``AgentResult.pensamientos``; para que el
    historial persistido lo conserve (``render_assistant_message`` lo separa
    al recargar el chat) se reconstruye el bloque si el texto no lo incluye.
    """
    if not pensamiento.strip() or "<think>" in texto:
        return texto
    return f"<think>{pensamiento.strip()}</think>\n\n{texto}".strip()


class StreamingMessage(Vertical):
    """Mensaje del asistente que se actualiza token a token.

    Integra el pensamiento del agente en una sección plegable que se muestra
    expandida durante la generación y se pliega al finalizar (pero permanece
    reabrible). El render se limita a ``RENDER_INTERVAL`` segundos para no
    reconstruir el panel Markdown en cada token.
    """

    RENDER_INTERVAL = 0.075

    def __init__(self, *, classes: str = "assistant-msg") -> None:
        super().__init__(classes=classes)
        self._content = ""
        self._thinking = ""
        self._finalized = False
        self._static: Static | None = None
        self._thinking_static: Static | None = None
        self._collapsible: Collapsible | None = None
        self._timer: Timer | None = None
        self._last_render = 0.0

    def compose(self) -> ComposeResult:
        self._thinking_static = Static("", classes="thinking-body")
        self._collapsible = Collapsible(
            self._thinking_static, title=THEME.thinking_label, collapsed=False
        )
        self._collapsible.styles.display = "none"
        yield self._collapsible
        self._static = Static("")
        yield self._static

    def on_mount(self) -> None:
        self._render_now()

    def update_text(self, content: str, thinking: str = "") -> None:
        """Acumula el texto entrante y programa un render limitado por intervalo."""
        self._content = content
        self._thinking = thinking
        if not self.is_running:
            self._render_now()
            return
        if self._timer is not None:
            return
        elapsed = time.monotonic() - self._last_render
        if elapsed >= self.RENDER_INTERVAL:
            self._render_now()
        else:
            self._timer = self.set_timer(self.RENDER_INTERVAL - elapsed, self._flush_render)

    def finalize(self, content: str, thinking: str = "") -> None:
        """Renderiza siempre el texto completo final y pliega el pensamiento."""
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        self._content = content
        self._thinking = thinking
        self._finalized = True
        self._render_now()

    def interrupt(self) -> str:
        """Cierra el streaming y conserva lo recibido, identificado como respuesta parcial."""
        partial = fusionar_pensamiento(self._content, self._thinking)
        notice = "[Respuesta parcial: generación interrumpida]"
        self.finalize(self._content + ("\n\n" if self._content else "") + notice, self._thinking)
        return f"{partial}\n\n{notice}" if partial else ""

    def _flush_render(self) -> None:
        self._timer = None
        self._render_now()

    def _render_now(self) -> None:
        self._last_render = time.monotonic()
        if self._collapsible is not None and self._thinking_static is not None:
            if self._thinking.strip():
                self._thinking_static.update(
                    Text(self._thinking.strip(), style=f"italic {THEME.thinking_color}")
                )
                self._collapsible.styles.display = "block"
                self._collapsible.collapsed = self._finalized
            else:
                self._collapsible.styles.display = "none"
        if self._static is not None:
            timestamp = datetime.now().strftime("%H:%M")
            self._static.update(self._build_panel(timestamp))

    def __rich__(self) -> Panel:
        timestamp = datetime.now().strftime("%H:%M")
        return self._build_panel(timestamp)

    def _build_panel(self, timestamp: str) -> Panel:
        cursor = Text("▍", style=f"bold {THEME.assistant_color}")
        if not self._finalized:
            body: RenderableType = Group(Markdown(self._content), cursor)
        else:
            body = Markdown(self._content)
        return Panel(
            body,
            title=f"MORGENSTERN {timestamp}".strip(),
            title_align="left",
            border_style=THEME.assistant_color,
        )


ChatRenderable = RenderableType | ToolCallWidget | AssistantMessageWidget | StreamingMessage


class Renderer:
    """Renderiza mensajes, confirmaciones y métricas como objetos Rich o widgets."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console(force_terminal=True)
        self.display_hook: Callable[[ChatRenderable, str], None] | None = None

    def _emit(self, renderable: ChatRenderable, classes: str = "system-msg") -> None:
        """Envía un renderable al hook de UI si está disponible."""
        if self.display_hook is not None:
            self.display_hook(renderable, classes)
        else:
            self.console.print(renderable)

    def render_item(self, item: Message | ToolCallMessage) -> ChatRenderable:
        """Renderiza un elemento del almacén."""
        if isinstance(item, Message):
            return self.render_message(item.role, item.content)
        return self.render_tool_call_widget(item)

    def render_message(
        self, role: str, content: str, *, timestamp: str | None = None
    ) -> ChatRenderable:
        """Renderiza un mensaje de chat con Markdown."""
        if role == "user":
            title = Text(f"You {timestamp or ''}".strip(), style=THEME.user_style())
            return Panel(
                Markdown(content),
                title=title,
                title_align="right",
                border_style=THEME.user_color,
            )
        if role == "assistant":
            return self.render_assistant_message(content, timestamp=timestamp)
        if role == "error":
            title = Text("Error", style=THEME.error_style())
            return Panel(
                Markdown(content),
                title=title,
                border_style=THEME.error_color,
            )
        title = Text("System", style=THEME.system_style())
        return Panel(
            Markdown(content),
            title=title,
            border_style=THEME.system_color,
        )

    def render_assistant_message(
        self, content: str, *, timestamp: str | None = None
    ) -> RenderableType | AssistantMessageWidget:
        """Renderiza un mensaje del asistente, separando el bloque <think>."""
        thinking_match = re.search(r"<think>(.*?)</think>", content, re.DOTALL)
        thinking = thinking_match.group(1).strip() if thinking_match else None
        clean_content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
        if thinking:
            return AssistantMessageWidget(
                Markdown(clean_content) if clean_content else "(sin respuesta final)",
                thinking,
                copy_text=clean_content,
                timestamp=timestamp,
            )
        title = Text(
            f"MORGENSTERN {timestamp or ''}".strip(), style=THEME.assistant_style()
        )
        return Panel(
            Markdown(clean_content),
            title=title,
            title_align="left",
            border_style=THEME.assistant_color,
        )

    def render_tool_call_widget(self, tool: ToolCallMessage) -> ToolCallWidget:
        """Renderiza una llamada a herramienta como widget plegable."""
        return ToolCallWidget(tool, self)

    def _tool_title(self, tool: ToolCallMessage) -> Text:
        badge_style = {
            "calling": THEME.thinking_color,
            "done": THEME.active_color,
            "error": THEME.error_color,
        }.get(tool.status, THEME.muted)
        title = Text()
        title.append("🔧 ", style=THEME.thinking_color)
        title.append(tool.tool_name, style="bold")
        title.append(" ")
        title.append(f"[{tool.status.upper()}]", style=badge_style)
        return title

    def _tool_args_renderable(self, tool: ToolCallMessage) -> RenderableType:
        args_text = json.dumps(tool.args, ensure_ascii=False, indent=2) if tool.args else "{}"
        return Panel(
            Syntax(args_text, "json", theme="monokai"),
            title="Arguments",
            border_style=THEME.muted,
        )

    def _tool_result_renderable(self, tool: ToolCallMessage) -> RenderableType:
        if not tool.result:
            return Text()
        border = THEME.error_color if tool.status == "error" else THEME.active_color
        result_text = tool.result
        if len(result_text) > 2000:
            result_text = result_text[:1997] + "..."
        return Panel(result_text, title="Result", border_style=border)

    def render_tool_call(self, tool: ToolCallMessage) -> RenderableType:
        """Renderiza una llamada a herramienta como Panel (fallback Rich)."""
        content = Text()
        content.append(self._tool_title(tool))
        content.append("\n")
        content.append(json.dumps(tool.args, ensure_ascii=False, indent=2), style=THEME.muted)
        if tool.result:
            content.append(f"\n{tool.result}", style="italic")
        return Panel(
            content,
            title="🔧 Tool",
            title_align="left",
            border_style=THEME.thinking_color if tool.status == "calling" else THEME.muted,
        )

    def render_confirmation(self, confirmation: Confirmation) -> RenderableType:
        """Renderiza una confirmación pendiente."""
        preview = confirmation.preview
        lines = preview.splitlines()
        if len(lines) > 40:
            preview = "\n".join(lines[:40]) + "\n\n... (preview truncado)"
        diff_renderable: RenderableType
        try:
            diff_renderable = Syntax(preview, "diff", theme="monokai")
        except Exception:
            diff_renderable = preview
        instrucciones = Text()
        instrucciones.append(confirmation.tool_name, style="bold")
        instrucciones.append(" quiere aplicar cambios en ")
        instrucciones.append(confirmation.task_id, style="bold")
        instrucciones.append("\nUsa ")
        instrucciones.append("/accept", style=f"bold {THEME.active_color}")
        instrucciones.append(" o ")
        instrucciones.append("/deny", style=f"bold {THEME.error_color}")
        es_creacion = (
            confirmation.tool_name.startswith("create") or "init" in confirmation.tool_name
        )
        return Panel(
            Group(instrucciones, Text(""), diff_renderable),
            title="⚠️ Confirmation required",
            title_align="left",
            border_style=THEME.error_color if es_creacion else THEME.thinking_color,
        )

    def render_cost_bar(self, cost: CostSnapshot | None) -> RenderableType:
        """Renderiza una barra de métricas de coste."""
        if cost is None:
            return Text()
        tokens = cost.tokens_total
        text = Text()
        text.append("Tokens: ", style="bold")
        text.append(f"{cost.tokens_entrada} in / {cost.tokens_salida} out = {tokens}  ")
        if cost.tokens_razonamiento:
            text.append("🧠 ", style=THEME.thinking_color)
            text.append(f"{cost.tokens_razonamiento} reasoning  ")
        text.append("Cost: ", style="bold")
        text.append(f"${cost.dinero_quemado_usd:.4f} USD")
        return text

    def print_system(self, text: str) -> None:
        """Imprime un mensaje de sistema."""
        self._emit(self.render_message("system", text), "system-msg")

    def print_error(self, text: str) -> None:
        """Imprime un mensaje de error."""
        self._emit(self.render_message("error", text), "system-msg")

    def print_thinking(self) -> Any:
        """Devuelve un contexto de spinner de pensamiento (modo REPL)."""
        return self.console.status(f"[{THEME.assistant_color}]Thinking...[/]")
