"""Tests de UX del chat: scroll anclado, streaming limitado y pensamiento visible."""

from __future__ import annotations

import asyncio
from importlib.resources import files
from unittest.mock import AsyncMock, MagicMock

import pytest
from rich.text import Text
from textual.widgets import Button

from herramientas.conversational_cli import theme as theme_mod
from herramientas.conversational_cli.app import MorgenTextualApp
from herramientas.conversational_cli.renderer import (
    StreamingMessage,
    fusionar_pensamiento,
)


def _fill_chat(app: MorgenTextualApp, n: int = 40) -> None:
    """Llena el chat con mensajes altos para forzar el overflow."""
    for i in range(n):
        app.chat.add(Text(f"mensaje {i}\n" + "línea\n" * 6), classes="system-msg")


# ---------------------------------------------------------------------------
# Scroll anclado
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_chat_anclado_sigue_al_fondo() -> None:
    """Con el usuario al fondo, el chat sigue el contenido nuevo."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        _fill_chat(app)
        await pilot.pause()
        assert app.chat.max_scroll_y > 0
        assert app.chat.scroll_y == app.chat.max_scroll_y
        app.chat.add(Text("nuevo\n" + "línea\n" * 6), classes="system-msg")
        await pilot.pause()
        assert app.chat.scroll_y == app.chat.max_scroll_y


@pytest.mark.asyncio
async def test_chat_desanclado_no_se_mueve_y_avisa() -> None:
    """Estando subido, nada mueve la vista y aparece el indicador flotante."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        _fill_chat(app)
        await pilot.pause()
        app.chat.scroll_up(animate=False)
        await pilot.pause()
        assert not app.chat._pinned
        posicion = app.chat.scroll_y
        assert posicion < app.chat.max_scroll_y

        app.chat.add(Text("nuevo\n" + "línea\n" * 6), classes="system-msg")
        await pilot.pause()
        assert app.chat.scroll_y == posicion
        indicador = app.query_one("#jump-bottom", Button)
        assert indicador.styles.display == "block"


@pytest.mark.asyncio
async def test_jump_bottom_reanuda_el_scroll() -> None:
    """Pulsar el indicador baja al fondo y lo oculta."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        _fill_chat(app)
        await pilot.pause()
        app.chat.scroll_up(animate=False)
        await pilot.pause()
        app.chat.add(Text("nuevo\n" + "línea\n" * 6), classes="system-msg")
        await pilot.pause()

        app.query_one("#jump-bottom", Button).press()
        await pilot.pause()
        assert app.chat.scroll_y == app.chat.max_scroll_y
        assert app.query_one("#jump-bottom", Button).styles.display == "none"
        assert app.chat._pinned

        # Tras reanudar, el chat vuelve a seguir al contenido nuevo.
        app.chat.add(Text("otro\n" + "línea\n" * 6), classes="system-msg")
        await pilot.pause()
        assert app.chat.scroll_y == app.chat.max_scroll_y


@pytest.mark.asyncio
async def test_volver_al_fondo_manualmente_reengancha() -> None:
    """Si el usuario baja hasta el fondo a mano, el ancla se reengancha."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        _fill_chat(app)
        await pilot.pause()
        app.chat.scroll_up(animate=False)
        await pilot.pause()
        assert not app.chat._pinned

        app.chat.scroll_down(animate=False)
        await pilot.pause()
        assert app.chat.scroll_y == app.chat.max_scroll_y
        assert app.chat._pinned
        assert app.query_one("#jump-bottom", Button).styles.display == "none"


@pytest.mark.asyncio
async def test_ctrl_u_d_navegan_el_chat() -> None:
    """Ctrl+U / Ctrl+D mueven el chat aunque el input tenga el foco."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        _fill_chat(app)
        await pilot.pause()
        app.input_box.focus()
        app.action_chat_page_up()
        await pilot.pause()
        assert app.chat.scroll_y < app.chat.max_scroll_y
        assert not app.chat._pinned
        app.action_chat_page_down()
        await pilot.pause()
        assert app.chat.scroll_y == app.chat.max_scroll_y


# ---------------------------------------------------------------------------
# Streaming limitado (throttling)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_streaming_limita_los_renders(monkeypatch: pytest.MonkeyPatch) -> None:
    """N update_text rápidos producen pocos renders; finalize renderiza todo."""
    renders = 0
    original = StreamingMessage._render_now

    def _spy(self: StreamingMessage) -> None:
        nonlocal renders
        renders += 1
        original(self)

    monkeypatch.setattr(StreamingMessage, "_render_now", _spy)

    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        widget = StreamingMessage()
        app.chat.add(widget, classes="assistant-msg")
        await pilot.pause()
        renders = 0

        for i in range(10):
            widget.update_text(f"texto {i}")
        # Como mucho un render inmediato; el resto queda diferido al timer.
        assert renders <= 1

        await asyncio.sleep(StreamingMessage.RENDER_INTERVAL + 0.1)
        await pilot.pause()
        assert renders <= 2

        antes = renders
        widget.finalize("texto 9")
        assert renders == antes + 1
        assert widget._content == "texto 9"


@pytest.mark.asyncio
async def test_finalize_siempre_renderiza_sin_timer(monkeypatch: pytest.MonkeyPatch) -> None:
    """finalize renderiza el contenido final aunque no haya timer pendiente."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        widget = StreamingMessage()
        app.chat.add(widget, classes="assistant-msg")
        await pilot.pause()
        widget.finalize("respuesta completa")
        await pilot.pause()
        assert widget._finalized
        assert widget._content == "respuesta completa"
        assert widget._timer is None


# ---------------------------------------------------------------------------
# Pensamiento visible
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pensamiento_visible_en_vivo_y_plegado_al_final() -> None:
    """El pensamiento se ve expandido durante el stream y se pliega al final."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        widget = StreamingMessage()
        app.chat.add(widget, classes="assistant-msg")
        await pilot.pause()
        assert widget._collapsible is not None
        assert widget._collapsible.styles.display == "none"

        widget.update_text("", "estoy razonando")
        await asyncio.sleep(StreamingMessage.RENDER_INTERVAL + 0.1)
        await pilot.pause()
        assert widget._collapsible.styles.display == "block"
        assert widget._collapsible.collapsed is False

        widget.finalize("respuesta", "estoy razonando")
        await pilot.pause()
        # Al finalizar se pliega pero permanece en el mensaje (reabrible).
        assert widget._collapsible.collapsed is True
        assert widget._collapsible.styles.display == "block"
        assert widget._thinking == "estoy razonando"


def test_fusionar_pensamiento_inserta_bloque_think() -> None:
    assert (
        fusionar_pensamiento("respuesta", "razonamiento")
        == "<think>razonamiento</think>\n\nrespuesta"
    )


def test_fusionar_pensamiento_no_duplica_bloque() -> None:
    texto = "<think>ya está</think>\n\nrespuesta"
    assert fusionar_pensamiento(texto, "otro") == texto


def test_fusionar_pensamiento_vacio_no_cambia_texto() -> None:
    assert fusionar_pensamiento("respuesta", "") == "respuesta"


@pytest.mark.asyncio
async def test_run_agent_persiste_el_pensamiento_en_el_historial() -> None:
    """El mensaje del asistente guardado conserva el bloque <think>."""
    result = MagicMock()
    result.texto = "Respuesta final."
    result.cost = None
    result.historial = []
    result.pending_confirmation = None
    result.pensamientos = ["razonamiento del agente"]

    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.agent_controller.run = AsyncMock(return_value=result)  # type: ignore[method-assign]
        await app._run_agent("hola", [], len(app.session.store))
        await pilot.pause()

    guardado = app.session.store.last_assistant_message()
    assert guardado is not None
    assert "<think>razonamiento del agente</think>" in guardado
    assert "Respuesta final." in guardado


def test_historial_recargado_conserva_el_pensamiento() -> None:
    """El renderer separa el bloque <think> persistido en un widget plegable."""
    from herramientas.conversational_cli.renderer import (
        AssistantMessageWidget,
        Renderer,
    )

    renderer = Renderer()
    widget = renderer.render_assistant_message(
        fusionar_pensamiento("respuesta", "razonamiento")
    )
    assert isinstance(widget, AssistantMessageWidget)
    assert widget._thinking == "razonamiento"


# ---------------------------------------------------------------------------
# Burbujas y tema
# ---------------------------------------------------------------------------


def test_css_burbujas_diferenciadas() -> None:
    """Las burbujas user/assistant/system/tool tienen fondos y bordes propios."""
    css = files("herramientas.conversational_cli").joinpath("app.tcss").read_text()
    assert ".user-msg" in css and "border-left: thick $success" in css
    assert ".assistant-msg" in css and "border-left: thick $accent" in css
    assert ".system-msg" in css and "$text-muted" in css
    assert ".tool-msg" in css
    assert "#chat { height: 1fr; background: $background;" in css


def test_tema_oscuro_mas_oscuro_propagado() -> None:
    """La paleta oscura nueva se propaga por set_theme y al tema de Textual."""
    try:
        theme_mod.set_theme("oscuro")
        assert theme_mod.THEME.background == "#0b1120"
        assert theme_mod.THEME.surface == "#111827"
        textual_theme = MorgenTextualApp._build_textual_theme()
        assert textual_theme.background == theme_mod.THEME.background
        assert textual_theme.surface == theme_mod.THEME.surface
        assert textual_theme.dark is True
    finally:
        theme_mod.set_theme("oscuro")


@pytest.mark.asyncio
async def test_refresh_theme_refleja_los_hex_nuevos() -> None:
    """refresh_theme regenera las variables CSS con la paleta oscurecida."""
    app = MorgenTextualApp()
    try:
        async with app.run_test() as pilot:
            theme_mod.set_theme("oscuro")
            app.refresh_theme()
            await pilot.pause()
            variables = app.get_css_variables()
            assert variables["background"].lower() == "#0b1120"
            assert variables["surface"].lower() == "#111827"
    finally:
        theme_mod.set_theme("oscuro")
