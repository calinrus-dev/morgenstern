"""Tests de las correcciones de auditoría del CLI conversacional (lado app).

Cubre:
- Bug 1.1: digest único de resultados (tool calls y confirmaciones no duplicados).
- Bug 1.2 (app): persistencia del chat al salir.
- Bug 1.4: tarea del agente cancelable con Escape.
- Bug 1.5 (app): ``refresh_theme`` regenera el CSS de Textual.
- Bug 1.8: adjuntos ``@fichero`` con contenido real en el contexto.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from herramientas.conversational_cli import theme as theme_mod
from herramientas.conversational_cli.agent_controller import AgentController
from herramientas.conversational_cli.app import MorgenTextualApp
from herramientas.conversational_cli.input_handler import (
    ATTACHMENT_MAX_BYTES,
    read_attachment,
)
from herramientas.conversational_cli.message_store import Message, ToolCallMessage
from herramientas.conversational_cli.session import ConversationalSession


def _fake_agent_result() -> MagicMock:
    """Resultado de agente con un tool call y una confirmación pendiente."""
    result = MagicMock()
    result.texto = "Respuesta final."
    result.cost = None
    result.historial = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_1",
                    "function": {"name": "read", "arguments": '{"ruta": "notas.md"}'},
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_1",
            "name": "read",
            "content": "contenido",
        },
    ]
    result.pending_confirmation = {
        "tool_name": "create_artifact",
        "task_id": "task-1",
        "preview": "diff...",
        "arguments": {},
    }
    return result


# ---------------------------------------------------------------------------
# Bug 1.1 — digest único
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_agent_no_duplica_tool_calls_ni_confirmaciones() -> None:
    """Tras el flujo completo hay exactamente 1 ToolCallMessage y 1 confirmación."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.session.set_auto_mode(True)
        app.session._morgen.llm_client = MagicMock(
            proveedor="mock", model="mock", generate=MagicMock()
        )
        with patch(
            "herramientas.conversational_cli.agent_controller.AgentLoop"
        ) as mock_loop:
            mock_loop.return_value.run = AsyncMock(return_value=_fake_agent_result())
            await app._run_agent("hola", [], len(app.session.store))
        await pilot.pause()

    tool_calls = [m for m in app.session.store if isinstance(m, ToolCallMessage)]
    assert len(tool_calls) == 1
    assert len(app.session.store.pending_confirmations) == 1
    assert app.session.store.pending_confirmations[0].task_id == "task-1"


# ---------------------------------------------------------------------------
# Bug 1.4 — cancelación de la generación
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_escape_cancela_generacion_en_curso() -> None:
    """Cancelar la task del agente deja la app en estado consistente."""

    async def _slow_run(*args: object, **kwargs: object) -> None:
        await asyncio.sleep(60)

    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.agent_controller.run = _slow_run  # type: ignore[method-assign]
        app._on_fail = MagicMock()  # type: ignore[method-assign]
        app.busy = True
        app._agent_task = asyncio.create_task(app._run_agent("hola", [], 0))
        await pilot.pause()

        app.action_cancel_generation()
        assert app._agent_task is not None
        await asyncio.wait_for(asyncio.shield(app._agent_task), timeout=5)
        await pilot.pause()

        assert app.busy is False
        app._on_fail.assert_not_called()
        avisos = [
            m.content
            for m in app.session.store
            if isinstance(m, Message) and "cancelada" in m.content
        ]
        assert avisos, "Debe registrarse un aviso de generación cancelada"


@pytest.mark.asyncio
async def test_escape_sin_generacion_no_hace_nada() -> None:
    """Sin generación activa, la acción de cancelar es un no-op."""
    app = MorgenTextualApp()
    async with app.run_test() as pilot:
        app.action_cancel_generation()
        await pilot.pause()
        assert app.busy is False
        assert app.is_running


# ---------------------------------------------------------------------------
# Bug 1.2 (app) — persistencia del chat al salir
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_persist_chat_on_exit_usa_save_chat_publico() -> None:
    app = MorgenTextualApp()
    async with app.run_test():
        app.session.save_chat = MagicMock()  # type: ignore[method-assign]
        app._persist_chat_on_exit()
        app.session.save_chat.assert_called_once_with()


@pytest.mark.asyncio
async def test_persist_chat_on_exit_fallback_a_auto_save(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si no existe ``save_chat`` público, cae al método privado."""
    app = MorgenTextualApp()
    async with app.run_test():
        monkeypatch.delattr(ConversationalSession, "save_chat")
        app.session._auto_save_chat = MagicMock()  # type: ignore[method-assign]
        app._persist_chat_on_exit()
        app.session._auto_save_chat.assert_called_once_with()


@pytest.mark.asyncio
async def test_persist_chat_on_exit_no_bloquea_si_falla() -> None:
    app = MorgenTextualApp()
    async with app.run_test():
        app.session.save_chat = MagicMock(  # type: ignore[method-assign]
            side_effect=RuntimeError("disco lleno")
        )
        app._persist_chat_on_exit()  # no debe propagar


@pytest.mark.asyncio
async def test_action_quit_persiste_el_chat() -> None:
    app = MorgenTextualApp()
    async with app.run_test():
        app.session.save_chat = MagicMock()  # type: ignore[method-assign]
        await app.action_quit()
        assert app.session.save_chat.called


# ---------------------------------------------------------------------------
# Bug 1.5 (app) — refresh_theme regenera el CSS de Textual
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_refresh_theme_actualiza_variables_css() -> None:
    """Tras mutar THEME, ``refresh_theme`` actualiza las variables CSS."""
    app = MorgenTextualApp()
    original_primary = theme_mod.THEME.primary
    try:
        async with app.run_test() as pilot:
            assert app.theme == "morgenstern"
            object.__setattr__(theme_mod.THEME, "primary", "#ff0000")
            app.refresh_theme()
            await pilot.pause()
            assert app.theme == "morgenstern"
            assert app.get_theme("morgenstern").primary.lower() == "#ff0000"
            # Textual reprocesa los colores al generar el sistema CSS; lo
            # relevante es que las variables activas salgan del tema propio.
            esperado = app.get_theme("morgenstern").to_color_system().generate()
            assert app.get_css_variables()["primary"] == esperado["primary"]
    finally:
        object.__setattr__(theme_mod.THEME, "primary", original_primary)


@pytest.mark.asyncio
async def test_refresh_theme_tras_set_theme_claro() -> None:
    """``set_theme('claro')`` + ``refresh_theme`` regenera el CSS en modo claro."""
    app = MorgenTextualApp()
    try:
        async with app.run_test() as pilot:
            theme_mod.set_theme("claro")
            app.refresh_theme()
            await pilot.pause()
            variables = app.get_css_variables()
            assert variables["surface"].lower() == theme_mod.THEME.surface.lower()
            assert app.current_theme.dark is False
    finally:
        theme_mod.set_theme("oscuro")


@pytest.mark.asyncio
async def test_refresh_theme_tolera_apply_to_app_ausente_o_roto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si ``apply_to_app`` no existe o falla, el refresh no se rompe."""
    app = MorgenTextualApp()
    async with app.run_test():
        monkeypatch.delattr(theme_mod, "apply_to_app", raising=False)
        app.refresh_theme()

        monkeypatch.setattr(
            theme_mod,
            "apply_to_app",
            MagicMock(side_effect=RuntimeError("api incompatible")),
            raising=False,
        )
        app.refresh_theme()  # no debe propagar


# ---------------------------------------------------------------------------
# Bug 1.8 — adjuntos con contenido real
# ---------------------------------------------------------------------------


def test_read_attachment_incluye_contenido(tmp_path: Path) -> None:
    (tmp_path / "notas.md").write_text("contenido secreto", encoding="utf-8")
    contexto = read_attachment("notas.md", tmp_path)
    assert contexto.startswith("--- Adjunto: notas.md ---")
    assert "contenido secreto" in contexto


def test_read_attachment_inexistente_no_rompe(tmp_path: Path) -> None:
    contexto = read_attachment("fantasma.md", tmp_path)
    assert "--- Adjunto: fantasma.md ---" in contexto
    assert "no existe" in contexto


def test_read_attachment_binario_no_rompe(tmp_path: Path) -> None:
    (tmp_path / "bin.dat").write_bytes(b"\xff\xfe\x00\x01\x9c")
    contexto = read_attachment("bin.dat", tmp_path)
    assert "binario" in contexto


def test_read_attachment_trunca_ficheros_grandes(tmp_path: Path) -> None:
    (tmp_path / "grande.txt").write_text("x" * (ATTACHMENT_MAX_BYTES + 100), encoding="utf-8")
    contexto = read_attachment("grande.txt", tmp_path)
    assert "truncado" in contexto
    assert len(contexto) < ATTACHMENT_MAX_BYTES + 500


def test_read_attachment_ruta_absoluta(tmp_path: Path) -> None:
    ruta = tmp_path / "abs.txt"
    ruta.write_text("absoluto", encoding="utf-8")
    contexto = read_attachment(str(ruta))
    assert "absoluto" in contexto


@pytest.mark.asyncio
async def test_controller_contexto_adjuntos_lee_contenido(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El contexto del agente incluye el contenido real, no solo el nombre."""
    proyecto_dir = tmp_path / "proyectos" / "demo"
    proyecto_dir.mkdir(parents=True)
    (proyecto_dir / "notas.md").write_text("lore importante", encoding="utf-8")
    monkeypatch.setattr(
        "herramientas.conversational_cli.agent_controller.ROOT_DIR", tmp_path
    )

    session = ConversationalSession()
    controller = AgentController(session=session, renderer=MagicMock())
    session.set_auto_mode(True)
    session._morgen.llm_client = MagicMock(
        proveedor="mock", model="mock", generate=MagicMock()
    )
    session.set_active_project("demo")

    with patch(
        "herramientas.conversational_cli.agent_controller.AgentLoop"
    ) as mock_loop:
        mock_loop.return_value.run = AsyncMock(
            return_value=MagicMock(
                texto="ok", pasos=1, historial=[], pending_confirmation=None
            )
        )
        await controller.run("resume esto", attachments=["notas.md", "ausente.md"])

    _args, kwargs = mock_loop.return_value.run.call_args
    context_lines = kwargs.get("context_lines", [])
    contexto = "\n".join(context_lines)
    assert "--- Adjunto: notas.md ---" in contexto
    assert "lore importante" in contexto
    assert "--- Adjunto: ausente.md ---" in contexto
    assert "no existe" in contexto
