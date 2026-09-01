"""Tests del renderer del CLI conversacional."""

from __future__ import annotations

from rich.console import Console, RenderableType

from herramientas.conversational_cli.message_store import Confirmation
from herramientas.conversational_cli.renderer import Renderer
from herramientas.conversational_cli.theme import THEME


def _render_to_text(renderable: RenderableType) -> str:
    console = Console(record=True, force_terminal=True, width=100)
    console.print(renderable)
    return console.export_text()


def _confirmation(tool_name: str) -> Confirmation:
    return Confirmation(
        tool_name=tool_name,
        task_id="task-1",
        preview="--- a/texto.md\n+++ b/texto.md",
        arguments={},
    )


def test_render_confirmation_incluye_instrucciones() -> None:
    renderer = Renderer()
    texto = _render_to_text(renderer.render_confirmation(_confirmation("create_artifact")))
    assert "create_artifact" in texto
    assert "task-1" in texto
    assert "/accept" in texto
    assert "/deny" in texto


def test_render_confirmation_borde_error_en_creacion() -> None:
    renderer = Renderer()
    for tool_name in ("create_artifact", "create_arc", "init_project"):
        panel = renderer.render_confirmation(_confirmation(tool_name))
        assert panel.border_style == THEME.error_color


def test_render_confirmation_borde_neutro_en_edicion() -> None:
    renderer = Renderer()
    panel = renderer.render_confirmation(_confirmation("edit_staging"))
    assert panel.border_style == THEME.thinking_color
