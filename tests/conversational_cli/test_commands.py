"""Tests de los comandos slash del CLI conversacional."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from rich.console import Console

from herramientas import bricks
from herramientas.conversational_cli import theme as theme_mod
from herramientas.conversational_cli.commands import (
    CommandContext,
    cmd_auto,
    cmd_chat,
    cmd_clear,
    cmd_context,
    cmd_copy,
    cmd_fallback,
    cmd_goal,
    cmd_help,
    cmd_history,
    cmd_model,
    cmd_provider,
    cmd_save,
    cmd_stream,
    cmd_theme,
    cmd_todo,
    execute_command,
)
from herramientas.conversational_cli.message_store import Confirmation
from herramientas.conversational_cli.renderer import Renderer
from herramientas.conversational_cli.session import ConversationalSession
from herramientas.services.use_cases import UseCaseCallbacks


@pytest.fixture
def captured_renderer() -> tuple[Renderer, Console]:
    console = Console(record=True, force_terminal=True)
    return Renderer(console), console


@pytest.fixture
def command_context(captured_renderer: tuple[Renderer, Console]) -> CommandContext:
    renderer, console = captured_renderer
    session = ConversationalSession()
    callbacks = UseCaseCallbacks(
        log=MagicMock(),
        phase=MagicMock(),
        ok=MagicMock(),
        fail=MagicMock(),
    )
    return CommandContext(
        session=session,
        renderer=renderer,
        console=console,
        callbacks=callbacks,
    )


def test_cmd_help(command_context: CommandContext) -> None:
    cmd_help(command_context, "")
    assert "MORGENSTERN" in command_context.console.export_text()


def test_cmd_clear(command_context: CommandContext) -> None:
    command_context.session.store.add_user("hola")
    cmd_clear(command_context, "")
    assert len(command_context.session.store) == 0


@pytest.mark.asyncio
async def test_execute_command_unknown(command_context: CommandContext) -> None:
    await execute_command(command_context, "/unknown", "")
    assert "desconocido" in command_context.console.export_text()


@pytest.mark.asyncio
async def test_cmd_project_sets_active(command_context: CommandContext) -> None:
    bricks.init_proyecto("demo")
    await execute_command(command_context, "/project", "demo")
    assert command_context.session.project == "demo"
    assert "demo" in command_context.console.export_text()


@pytest.mark.asyncio
async def test_cmd_status_with_mocked_registry(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.ToolRegistry",
        return_value=MagicMock(execute=AsyncMock(return_value={"resultado": "ok"})),
    ):
        await execute_command(command_context, "/status", "")
    assert "ok" in command_context.console.export_text()


@pytest.mark.asyncio
async def test_cmd_build_requires_leaf(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    await execute_command(command_context, "/build", "")
    assert "hoja" in command_context.console.export_text().lower()


@pytest.mark.asyncio
async def test_cmd_export_entregables(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.use_cases.exportar_entregables",
        new=AsyncMock(),
    ) as mock_export:
        await execute_command(command_context, "/export", "")
        mock_export.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_autopilot_plan_and_confirm(
    command_context: CommandContext,
) -> None:
    command_context.session.set_active_project("demo")
    plan = [{"slugs": ["001_arco", "001_cap"], "descripcion": "Escribir"}]
    with patch(
        "herramientas.conversational_cli.commands.ApplicationService",
        return_value=MagicMock(planificar_autopilot=AsyncMock(return_value=plan)),
    ):
        await execute_command(command_context, "/autopilot", "objetivo de prueba")
    assert command_context.session.pending_autopilot_plan == plan
    assert command_context.session.pending_autopilot_objective == "objetivo de prueba"
    exported = command_context.console.export_text().lower()
    assert "/accept" in exported
    assert "escribir" in exported


@pytest.mark.asyncio
async def test_cmd_autopilot_plan_and_deny(
    command_context: CommandContext,
) -> None:
    command_context.session.set_active_project("demo")
    plan = [{"slugs": ["001_arco", "001_cap"], "descripcion": "Escribir"}]
    command_context.session.set_pending_autopilot(plan, "objetivo de prueba")
    await execute_command(command_context, "/deny", "")
    assert command_context.session.pending_autopilot_plan is None
    assert "cancelado" in command_context.console.export_text().lower()


def test_cmd_model_changes_llm(command_context: CommandContext) -> None:
    with patch.object(command_context.session, "change_llm") as mock_change:
        cmd_model(command_context, "mock modelo-x")
        mock_change.assert_called_once_with("mock", "modelo-x")


def test_cmd_save(command_context: CommandContext) -> None:
    with patch.object(command_context.session, "save_chat") as mock_save:
        cmd_save(command_context, "")
        mock_save.assert_called_once()


@pytest.mark.asyncio
async def test_cmd_global(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    await execute_command(command_context, "/global", "")
    assert command_context.session.project is None
    assert "global" in command_context.console.export_text().lower()


@pytest.mark.asyncio
async def test_cmd_model_list_opens_picker(command_context: CommandContext) -> None:
    command_context.open_model_picker = MagicMock()
    await execute_command(command_context, "/model", "")
    command_context.open_model_picker.assert_called_once()


@pytest.mark.asyncio
async def test_cmd_model_list_headless_muestra_lista(command_context: CommandContext) -> None:
    await execute_command(command_context, "/model", "")
    exported = command_context.console.export_text()
    assert "Proveedores y modelos" in exported


@pytest.mark.asyncio
async def test_cmd_model_with_args_changes_llm(command_context: CommandContext) -> None:
    await execute_command(command_context, "/model", "mock modelo-x")
    exported = command_context.console.export_text()
    assert "Modelo cambiado" in exported


@pytest.mark.asyncio
async def test_cmd_create_project(command_context: CommandContext) -> None:
    with patch(
        "herramientas.conversational_cli.commands.StructureService"
    ) as mock_structure:
        mock_structure.return_value.preview_init_project.return_value = "preview"
        await execute_command(command_context, "/create", "project mi_obra")
    exported = command_context.console.export_text()
    assert "preview" in exported
    assert "/accept" in exported


@pytest.mark.asyncio
async def test_cmd_node_requires_project(command_context: CommandContext) -> None:
    await execute_command(command_context, "/node", "")
    assert "proyecto activo" in command_context.console.export_text().lower()


def test_cmd_goal_set_and_clear(command_context: CommandContext) -> None:
    cmd_goal(command_context, "escribir tres capítulos")
    assert command_context.session.goal == "escribir tres capítulos"
    cmd_goal(command_context, "")
    assert command_context.session.goal is None


def test_cmd_auto_toggles(command_context: CommandContext) -> None:
    assert not command_context.session.auto_mode
    cmd_auto(command_context, "")
    assert command_context.session.auto_mode
    cmd_auto(command_context, "")  # type: ignore[unreachable]
    assert not command_context.session.auto_mode


def test_cmd_todo_add_and_list(command_context: CommandContext) -> None:
    cmd_todo(command_context, "add revisar canon")
    assert len(command_context.session.todo_items) == 1
    cmd_todo(command_context, "list")
    assert "revisar canon" in command_context.console.export_text()


def test_cmd_todo_done_and_remove(command_context: CommandContext) -> None:
    cmd_todo(command_context, "add tarea 1")
    item_id = command_context.session.todo_items[0].id
    cmd_todo(command_context, f"done {item_id}")
    assert command_context.session.todo_items[0].status.value == "done"
    cmd_todo(command_context, f"remove {item_id}")
    assert len(command_context.session.todo_items) == 0


def test_cmd_provider(command_context: CommandContext) -> None:
    cmd_provider(command_context, "")
    exported = command_context.console.export_text()
    assert "kimi" in exported
    assert "openai" in exported


def test_cmd_copy_copies_last_assistant_message(command_context: CommandContext) -> None:
    command_context.session.store.add_assistant("respuesta secreta")
    with patch(
        "herramientas.conversational_cli.commands.copy_to_clipboard",
        return_value=True,
    ) as mock_copy:
        cmd_copy(command_context, "")
        mock_copy.assert_called_once_with("respuesta secreta")


def test_cmd_copy_no_assistant_message(command_context: CommandContext) -> None:
    with patch("herramientas.conversational_cli.commands.copy_to_clipboard") as mock_copy:
        cmd_copy(command_context, "")
        mock_copy.assert_not_called()


def test_cmd_theme_toggle(command_context: CommandContext) -> None:
    original = theme_mod.THEME
    cmd_theme(command_context, "claro")
    assert theme_mod.THEME.background == "#f8fafc"
    cmd_theme(command_context, "oscuro")
    assert theme_mod.THEME.background == original.background


@pytest.mark.asyncio
async def test_cmd_stream(command_context: CommandContext) -> None:
    async def fake_stream(*_args: Any, **_kwargs: Any) -> AsyncIterator[str]:
        for word in ["Hola", " ", "mundo"]:
            yield word

    command_context.session._morgen.llm_client = MagicMock(
        generate_stream=fake_stream
    )
    await cmd_stream(command_context, "saluda")
    exported = command_context.console.export_text()
    assert "Hola mundo" in exported
    assert "Streaming finalizado" in exported


def test_cmd_fallback(command_context: CommandContext) -> None:
    cmd_fallback(command_context, "")
    exported = command_context.console.export_text()
    assert "Fallback local" in exported


@pytest.mark.asyncio
async def test_cmd_dashboard(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.DashboardService"
    ) as mock_dashboard:
        mock_dashboard.return_value.estado_proyecto.return_value = {
            "proyecto": "demo",
            "arcos": 1,
            "capitulos_con_texto": 2,
            "capitulos_total": 5,
            "progreso_porcentaje": 40.0,
            "palabras_totales": 3000,
            "artefactos_en_staging": 0,
            "tareas_pendientes_aprobadas": 0,
        }
        await execute_command(command_context, "/dashboard", "")
    exported = command_context.console.export_text()
    assert "Proyecto: demo" in exported
    assert "40.0%" in exported


@pytest.mark.asyncio
async def test_cmd_costs(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.conversational_cli.commands.DashboardService"
    ) as mock_dashboard:
        from herramientas.services import CostSnapshot

        mock_dashboard.return_value.resumen_costes.return_value = CostSnapshot(
            tokens_entrada=100,
            tokens_salida=50,
            tokens_razonamiento=10,
            dinero_quemado_usd=0.0123,
        )
        await execute_command(command_context, "/costs", "")
    exported = command_context.console.export_text()
    assert "Tokens entrada: 100" in exported
    assert "$0.0123" in exported


@pytest.mark.asyncio
async def test_cmd_checkpoint(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.services.git_checkpoint.GitCheckpointService"
    ) as mock_service:
        mock_service.return_value.checkpoint.return_value = "abc1234"
        await execute_command(command_context, "/checkpoint", "test")
    assert "abc1234" in command_context.console.export_text()


@pytest.mark.asyncio
async def test_cmd_restore(command_context: CommandContext) -> None:
    command_context.session.set_active_project("demo")
    with patch(
        "herramientas.services.git_checkpoint.GitCheckpointService"
    ) as mock_service:
        await execute_command(command_context, "/restore", "abc1234")
    mock_service.return_value.restore.assert_called_once_with("abc1234")


@pytest.mark.asyncio
async def test_cmd_doctor(command_context: CommandContext) -> None:
    with patch(
        "herramientas.doctor.ejecutar_diagnostico",
        new=AsyncMock(return_value=([], True)),
    ):
        await execute_command(command_context, "/doctor", "")
    assert "diagnóstico" in command_context.console.export_text().lower()


def test_cmd_history_default_limit(command_context: CommandContext) -> None:
    for i in range(25):
        command_context.session.store.add_user(f"msg {i}")
    cmd_history(command_context, "")
    exported = command_context.console.export_text()
    assert "Historial (20 de 25 mensajes)" in exported
    assert "msg 24" in exported
    assert "msg 0" not in exported


def test_cmd_history_all(command_context: CommandContext) -> None:
    for i in range(5):
        command_context.session.store.add_user(f"msg {i}")
    cmd_history(command_context, "all")
    exported = command_context.console.export_text()
    assert "Historial (5 de 5 mensajes)" in exported
    assert "msg 0" in exported


def test_cmd_history_search(command_context: CommandContext) -> None:
    command_context.session.store.add_user("hola mundo")
    command_context.session.store.add_user("otro mensaje")
    cmd_history(command_context, "search mundo")
    exported = command_context.console.export_text()
    assert "hola mundo" in exported
    assert "otro mensaje" not in exported


def test_cmd_history_invalid_argument(command_context: CommandContext) -> None:
    with pytest.raises(ValueError):
        cmd_history(command_context, "not_a_number")


@pytest.mark.asyncio
async def test_cmd_context_summary_global(command_context: CommandContext) -> None:
    await cmd_context(command_context, "")
    exported = command_context.console.export_text()
    assert "Contexto activo" in exported
    assert "modo global" in exported.lower()


@pytest.mark.asyncio
async def test_cmd_context_query_requires_project(command_context: CommandContext) -> None:
    with pytest.raises(ValueError):
        await cmd_context(command_context, "query sin proyecto")


def test_cmd_chat_empty_opens_picker_in_ui(command_context: CommandContext) -> None:
    command_context.open_chat_picker = MagicMock()
    cmd_chat(command_context, "")
    command_context.open_chat_picker.assert_called_once()


def test_cmd_project_alias_opens_picker_in_ui(command_context: CommandContext) -> None:
    command_context.open_project_picker = MagicMock()
    from herramientas.conversational_cli.commands import cmd_project

    cmd_project(command_context, "")
    command_context.open_project_picker.assert_called_once()


def test_cmd_model_alias_changes_llm(command_context: CommandContext) -> None:
    with patch.object(command_context.session, "change_llm") as mock_change:
        from herramientas.conversational_cli.commands import cmd_model

        cmd_model(command_context, "mock modelo-x")
        mock_change.assert_called_once_with("mock", "modelo-x")


@pytest.mark.asyncio
async def test_cmd_chat_empty_headless_muestra_uso(command_context: CommandContext) -> None:
    await execute_command(command_context, "/chat", "")
    assert "Uso: /chat" in command_context.console.export_text()


@pytest.fixture
def proyecto_tmp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[str, Path]:
    """Proyecto mínimo aislado en tmp_path para confirmaciones estructurales."""
    from herramientas import bricks
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    proyecto = "test_ip"
    (tmp_path / "proyectos" / proyecto).mkdir(parents=True)
    return proyecto, tmp_path


def _confirmacion_container(proyecto: str) -> Confirmation:
    return Confirmation(
        tool_name="create_container",
        task_id=f"{proyecto}/arco/genesis",
        preview="preview",
        arguments={
            "tipo": "arco",
            "slug": "genesis",
            "titulo": "Génesis",
            "ruta_padre": [],
        },
    )


def _confirmacion_system_prompt(proyecto: str) -> Confirmation:
    return Confirmation(
        tool_name="update_system_prompt",
        task_id=f"{proyecto}/system_prompt",
        preview="preview",
        arguments={"contenido": "Eres un agente de prueba."},
    )


def _ruta_system_prompt(tmp_path: Path, proyecto: str) -> Path:
    return tmp_path / "proyectos" / proyecto / ".agentes" / "prompts" / "agente_tui.md"


@pytest.mark.asyncio
async def test_cmd_accept_create_container(
    command_context: CommandContext, proyecto_tmp: tuple[str, Path]
) -> None:
    proyecto, tmp_path = proyecto_tmp
    command_context.session.set_active_project(proyecto)
    command_context.session.add_pending_confirmation(_confirmacion_container(proyecto))
    await execute_command(command_context, "/accept", "")
    arcos = tmp_path / "proyectos" / proyecto / "arcos"
    assert any(p.name.endswith("_genesis") for p in arcos.iterdir())
    assert "Contenedor creado" in command_context.console.export_text()


@pytest.mark.asyncio
async def test_cmd_deny_create_container(
    command_context: CommandContext, proyecto_tmp: tuple[str, Path]
) -> None:
    proyecto, tmp_path = proyecto_tmp
    command_context.session.set_active_project(proyecto)
    command_context.session.add_pending_confirmation(_confirmacion_container(proyecto))
    await execute_command(command_context, "/deny", "")
    arcos = tmp_path / "proyectos" / proyecto / "arcos"
    assert not arcos.exists() or not any(p.name.endswith("_genesis") for p in arcos.iterdir())
    assert "descartada" in command_context.console.export_text()


@pytest.mark.asyncio
async def test_cmd_accept_update_system_prompt(
    command_context: CommandContext, proyecto_tmp: tuple[str, Path]
) -> None:
    proyecto, tmp_path = proyecto_tmp
    command_context.session.set_active_project(proyecto)
    command_context.session.add_pending_confirmation(_confirmacion_system_prompt(proyecto))
    await execute_command(command_context, "/accept", "")
    ruta = _ruta_system_prompt(tmp_path, proyecto)
    assert ruta.read_text(encoding="utf-8") == "Eres un agente de prueba."
    assert "System prompt actualizado" in command_context.console.export_text()


@pytest.mark.asyncio
async def test_cmd_deny_update_system_prompt(
    command_context: CommandContext, proyecto_tmp: tuple[str, Path]
) -> None:
    proyecto, tmp_path = proyecto_tmp
    command_context.session.set_active_project(proyecto)
    command_context.session.add_pending_confirmation(_confirmacion_system_prompt(proyecto))
    await execute_command(command_context, "/deny", "")
    assert not _ruta_system_prompt(tmp_path, proyecto).exists()
    assert "descartada" in command_context.console.export_text()
