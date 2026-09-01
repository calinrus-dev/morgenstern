"""Tests de las correcciones de la auditoría del CLI conversacional.

Cubre los bugs 1.2 (guardar al salir), 1.3 (formatos de chat duales),
1.5 (tema en caliente), 1.6 (creación con confirmación), 1.7 (portapapeles
Windows), 1.9 (formato en /export de proyecto) y 1.10 (validación de slug).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from rich.console import Console

from herramientas.conversational_cli import theme as theme_mod
from herramientas.conversational_cli.clipboard import copy_to_clipboard
from herramientas.conversational_cli.commands import (
    CommandContext,
    cmd_exit,
    cmd_theme,
    execute_command,
)
from herramientas.conversational_cli.message_store import Message
from herramientas.conversational_cli.renderer import Renderer
from herramientas.conversational_cli.session import ConversationalSession
from herramientas.services.use_cases import UseCaseCallbacks


@pytest.fixture
def command_context() -> CommandContext:
    console = Console(record=True, force_terminal=True)
    session = ConversationalSession()
    callbacks = UseCaseCallbacks(
        log=MagicMock(),
        phase=MagicMock(),
        ok=MagicMock(),
        fail=MagicMock(),
    )
    return CommandContext(
        session=session,
        renderer=Renderer(console),
        console=console,
        callbacks=callbacks,
    )


@pytest.fixture
def restore_theme() -> Iterator[None]:
    yield
    theme_mod.set_theme("oscuro")


def _reload_store(session: ConversationalSession, history: list[dict]) -> None:
    session.store.clear()
    session.morgen_session.chat_history = history
    session._import_chat_history()


# ── Bug 1.2: el chat se guarda al salir ──────────────────────────────────


def test_cmd_exit_saves_chat(command_context: CommandContext, tmp_path: Path) -> None:
    ruta = tmp_path / "sesion_chat.json"
    session = command_context.session
    session.store.add_user("mensaje de prueba")
    with (
        patch.object(session.morgen_session, "_ruta_chat_persistente", return_value=ruta),
        pytest.raises(SystemExit),
    ):
        cmd_exit(command_context, "")
    data = json.loads(ruta.read_text(encoding="utf-8"))
    assert {"role": "user", "content": "mensaje de prueba"} in data


def test_cmd_exit_save_failure_does_not_block(
    command_context: CommandContext, caplog: pytest.LogCaptureFixture
) -> None:
    with (
        patch.object(
            command_context.session, "save_chat", side_effect=RuntimeError("boom")
        ),
        pytest.raises(SystemExit),
    ):
        cmd_exit(command_context, "")
    assert "No se pudo guardar el chat al salir" in caplog.text


# ── Bug 1.3: formatos de chat duales ─────────────────────────────────────


def test_import_chat_history_legacy_format(command_context: CommandContext) -> None:
    history = [
        {"rol": "user", "mensaje": "hola", "timestamp": "10:00"},
        {"rol": "agente", "mensaje": "respuesta", "timestamp": "10:01"},
        {"rol": "system", "mensaje": "aviso", "timestamp": "10:02"},
    ]
    _reload_store(command_context.session, history)
    mensajes = [m for m in command_context.session.store if isinstance(m, Message)]
    assert [(m.role, m.content) for m in mensajes] == [
        ("user", "hola"),
        ("assistant", "respuesta"),
        ("system", "aviso"),
    ]


def test_import_chat_history_mixed_format(command_context: CommandContext) -> None:
    history = [
        {"role": "user", "content": "nuevo"},
        {"rol": "agente", "mensaje": "legacy", "timestamp": "09:00"},
    ]
    _reload_store(command_context.session, history)
    mensajes = [m for m in command_context.session.store if isinstance(m, Message)]
    assert [(m.role, m.content) for m in mensajes] == [
        ("user", "nuevo"),
        ("assistant", "legacy"),
    ]


def test_save_chat_writes_canonical_format(
    command_context: CommandContext, tmp_path: Path
) -> None:
    ruta = tmp_path / "sesion_chat.json"
    session = command_context.session
    _reload_store(session, [{"rol": "agente", "mensaje": "legacy"}])
    with patch.object(session.morgen_session, "_ruta_chat_persistente", return_value=ruta):
        session.save_chat()
    data = json.loads(ruta.read_text(encoding="utf-8"))
    assert data == [{"role": "assistant", "content": "legacy"}]


# ── Bug 1.5: tema en caliente ────────────────────────────────────────────


def test_set_theme_mutates_in_place(restore_theme: None) -> None:
    from herramientas.conversational_cli.renderer import THEME as RENDERER_THEME

    assert RENDERER_THEME is theme_mod.THEME
    theme_mod.set_theme("claro")
    # El binding importado por el renderer ve el cambio sin reinstanciar.
    assert RENDERER_THEME.background == "#f8fafc"
    renderer = Renderer(Console(record=True))
    panel = renderer.render_message("user", "hola")
    assert panel.border_style == theme_mod.THEME.user_color


def test_set_theme_invalid() -> None:
    with pytest.raises(ValueError, match="Tema desconocido"):
        theme_mod.set_theme("inexistente")


def test_apply_to_app_updates_textual_theme(restore_theme: None) -> None:
    theme_mod.set_theme("claro")
    app = SimpleNamespace(theme="textual-dark", refresh=MagicMock())
    theme_mod.apply_to_app(app)
    assert app.theme == "textual-light"
    app.refresh.assert_called_once()


def test_cmd_theme_invokes_refresh_theme(
    command_context: CommandContext, restore_theme: None
) -> None:
    app = SimpleNamespace(refresh_theme=MagicMock())
    command_context.app = app  # type: ignore[attr-defined]
    cmd_theme(command_context, "claro")
    app.refresh_theme.assert_called_once()
    assert "claro" in command_context.console.export_text()


# ── Bug 1.6: creación estructural con confirmación ───────────────────────


@pytest.mark.asyncio
async def test_create_arc_waits_for_accept(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.StructureService"
    ) as mock_structure, patch(
        "herramientas.services.confirmation_service.StructureService", mock_structure
    ):
        mock_structure.return_value.preview_create_arc.return_value = "preview-arco"
        await execute_command(command_context, "/create", "arc genesis")
        mock_structure.return_value.create_arc.assert_not_called()

        pendientes = command_context.session.store.pending_confirmations
        assert len(pendientes) == 1
        assert pendientes[0].tool_name == "create_arc"

        await execute_command(command_context, "/accept", "")
        mock_structure.return_value.create_arc.assert_called_once_with(
            proyecto="demo",
            slug="genesis",
            titulo="Genesis",
            tipo_arco="desarrollo",
        )
    assert command_context.session.store.pending_confirmations == []


@pytest.mark.asyncio
async def test_create_arc_deny_discards(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.StructureService"
    ) as mock_structure:
        mock_structure.return_value.preview_create_arc.return_value = "preview-arco"
        await execute_command(command_context, "/create", "arc genesis")
        await execute_command(command_context, "/deny", "")
        mock_structure.return_value.create_arc.assert_not_called()
    assert command_context.session.store.pending_confirmations == []
    assert "descartada" in command_context.console.export_text().lower()


@pytest.mark.asyncio
async def test_create_chapter_waits_for_accept(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.StructureService"
    ) as mock_structure, patch(
        "herramientas.services.confirmation_service.StructureService", mock_structure
    ):
        mock_structure.return_value.preview_create_chapter.return_value = "preview-cap"
        await execute_command(command_context, "/create", "chapter 001_arco despertar")
        mock_structure.return_value.create_chapter.assert_not_called()

        pendientes = command_context.session.store.pending_confirmations
        assert len(pendientes) == 1
        assert pendientes[0].tool_name == "create_chapter"

        await execute_command(command_context, "/accept", "")
        mock_structure.return_value.create_chapter.assert_called_once_with(
            proyecto="demo",
            arco="001_arco",
            slug="despertar",
            titulo="Despertar",
            beat="desarrollo",
            tension=5,
            emocion="inquietud",
        )


@pytest.mark.asyncio
async def test_create_character_waits_for_accept(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.StructureService"
    ) as mock_structure, patch(
        "herramientas.services.confirmation_service.StructureService", mock_structure
    ):
        mock_structure.return_value.preview_create_character.return_value = "preview-pj"
        await execute_command(command_context, "/create", "character Vlad --rol protagonista")
        mock_structure.return_value.create_character.assert_not_called()

        await execute_command(command_context, "/accept", "")
        mock_structure.return_value.create_character.assert_called_once_with(
            proyecto="demo",
            nombre="Vlad",
            rol="protagonista",
        )


# ── Bug 1.7: portapapeles en Windows ─────────────────────────────────────


def test_clipboard_windows_preserves_quotes() -> None:
    texto = "comillas 'simples' y \"dobles\" y $variables"
    with (
        patch("herramientas.conversational_cli.clipboard.subprocess.run") as mock_run,
        patch("sys.platform", "win32"),
    ):
        assert copy_to_clipboard(texto) is True
    args, kwargs = mock_run.call_args
    assert kwargs["input"] == texto
    comando = " ".join(args[0])
    assert "Set-Clipboard" in comando
    # El texto no se interpola en el comando: viaja íntegro por stdin.
    assert texto not in comando


# ── Bug 1.9: /export respeta el formato en raíz de proyecto ─────────────


@pytest.mark.asyncio
async def test_export_project_root_passes_format(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.use_cases.exportar_entregables",
        new=AsyncMock(),
    ) as mock_export:
        await execute_command(command_context, "/export", "epub")
    mock_export.assert_awaited_once()
    assert mock_export.call_args.kwargs["formatos"] == {"epub"}


@pytest.mark.asyncio
async def test_export_project_root_without_format_exports_all(
    command_context: CommandContext,
) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.use_cases.exportar_entregables",
        new=AsyncMock(),
    ) as mock_export:
        await execute_command(command_context, "/export", "")
    assert mock_export.call_args.kwargs["formatos"] is None


@pytest.mark.asyncio
async def test_export_project_root_invalid_format(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.use_cases.exportar_entregables",
        new=AsyncMock(),
    ) as mock_export:
        await execute_command(command_context, "/export", "pdf")
    mock_export.assert_not_called()
    assert "no soportado" in command_context.console.export_text()


# ── Bug 1.10: /project valida la existencia del slug ─────────────────────


@pytest.mark.asyncio
async def test_project_invalid_slug_keeps_current(command_context: CommandContext) -> None:
    with patch(
        "herramientas.conversational_cli.commands.ApplicationService"
    ) as mock_app:
        mock_app.listar_proyectos.return_value = [SimpleNamespace(name="demo")]
        await execute_command(command_context, "/project", "noexiste")
    assert command_context.session.project is None
    assert "No existe el proyecto" in command_context.console.export_text()


@pytest.mark.asyncio
async def test_project_valid_slug_activates(command_context: CommandContext) -> None:
    with patch(
        "herramientas.conversational_cli.commands.ApplicationService"
    ) as mock_app:
        mock_app.listar_proyectos.return_value = [SimpleNamespace(name="demo")]
        await execute_command(command_context, "/project", "demo")
    assert command_context.session.project == "demo"
    assert "Proyecto activo: demo" in command_context.console.export_text()
