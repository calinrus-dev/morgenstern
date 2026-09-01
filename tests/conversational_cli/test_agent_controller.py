"""Tests del controlador del agente conversacional."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from herramientas.conversational_cli.agent_controller import AgentController
from herramientas.conversational_cli.message_store import (
    Confirmation,
    Message,
    ToolCallMessage,
)
from herramientas.conversational_cli.renderer import Renderer
from herramientas.conversational_cli.session import ConversationalSession


@pytest.fixture
def controller() -> AgentController:
    session = ConversationalSession()
    renderer = Renderer()
    return AgentController(session=session, renderer=renderer)


@pytest.mark.asyncio
async def test_run_without_llm_client(controller: AgentController) -> None:
    controller.session._morgen.llm_client = None
    result = await controller.run("hola")
    assert "No hay cliente LLM" in result.texto


@pytest.mark.asyncio
async def test_run_global_mode_builds_global_registry(controller: AgentController) -> None:
    controller.session.set_auto_mode(True)
    controller.session._morgen.llm_client = MagicMock(
        proveedor="mock", model="mock", generate=MagicMock()
    )
    with patch(
        "herramientas.conversational_cli.agent_controller.AgentLoop"
    ) as mock_loop:
        mock_loop.return_value.run = AsyncMock(
            return_value=MagicMock(
                texto="hola",
                pasos=1,
                historial=[],
                pending_confirmation=None,
            )
        )
        await controller.run("hola")
    args, kwargs = mock_loop.call_args
    registry = kwargs["tool_registry"]
    assert registry.__class__.__name__ == "GlobalToolRegistry"
    system_prompt = kwargs["system_prompt"]
    assert "list_projects" in system_prompt


@pytest.mark.asyncio
async def test_run_project_mode_builds_tool_registry(controller: AgentController) -> None:
    controller.session.set_auto_mode(True)
    controller.session.set_active_project("demo")
    controller.session._morgen.llm_client = MagicMock(
        proveedor="mock", model="mock", generate=MagicMock()
    )
    with patch(
        "herramientas.conversational_cli.agent_controller.AgentLoop"
    ) as mock_loop:
        mock_loop.return_value.run = AsyncMock(
            return_value=MagicMock(
                texto="hola",
                pasos=1,
                historial=[],
                pending_confirmation=None,
            )
        )
        await controller.run("hola")
    args, kwargs = mock_loop.call_args
    registry = kwargs["tool_registry"]
    assert registry.__class__.__name__ == "ToolRegistry"


@pytest.mark.asyncio
async def test_apply_init_project(controller: AgentController) -> None:
    confirmation = MagicMock(
        tool_name="init_project",
        task_id="mi_obra",
        arguments={"slug": "mi_obra", "genero": "fantasia"},
    )
    with patch(
        "herramientas.conversational_cli.agent_controller.StructureService"
    ) as mock_structure, patch.object(controller.session, "set_active_project") as mock_set:
        await controller._apply_init_project(confirmation, accepted=True)
    mock_structure.return_value.init_project.assert_called_once()
    mock_set.assert_called_once_with("mi_obra")


def test_digest_result_no_duplica_tool_calls(controller: AgentController) -> None:
    result = MagicMock()
    result.texto = "Respuesta final."
    result.historial = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_1",
                    "function": {
                        "name": "read",
                        "arguments": '{"ruta": "notas.md"}',
                    },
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
    result.pending_confirmation = None
    controller._digest_result(result)
    tool_calls = [m for m in controller.session.store if isinstance(m, ToolCallMessage)]
    assert len(tool_calls) == 1
    assert tool_calls[0].tool_name == "read"
    assert tool_calls[0].result == "contenido"


def test_digest_result_skip_assistant_no_anade_mensaje(controller: AgentController) -> None:
    result = MagicMock()
    result.texto = "Respuesta final."
    result.historial = []
    result.pending_confirmation = None
    controller._digest_result(result, skip_assistant=True)
    assert controller.session.store.last_assistant_message() is None


@pytest.mark.asyncio
async def test_run_passes_chat_history_to_agent(controller: AgentController) -> None:
    controller.session.set_auto_mode(True)
    controller.session.store.add_user("primera pregunta")
    controller.session.store.add_assistant("primera respuesta")
    controller.session._morgen.llm_client = MagicMock(
        proveedor="mock", model="mock", generate=MagicMock()
    )
    with patch(
        "herramientas.conversational_cli.agent_controller.AgentLoop"
    ) as mock_loop:
        mock_loop.return_value.run = AsyncMock(
            return_value=MagicMock(
                texto="respuesta con memoria",
                pasos=1,
                historial=[],
                pending_confirmation=None,
            )
        )
        await controller.run("segunda pregunta")
    _args, kwargs = mock_loop.return_value.run.call_args
    history = kwargs.get("history", [])
    assert any("primera pregunta" in str(m.get("content", "")) for m in history)
    assert any("primera respuesta" in str(m.get("content", "")) for m in history)


def _respuesta_chat(texto: str = "hola chat") -> MagicMock:
    return MagicMock(
        texto=texto,
        tokens_entrada=10,
        tokens_salida=5,
        tokens_razonamiento=None,
        pensamiento=None,
    )


@pytest.mark.asyncio
async def test_chat_mode_no_usa_agent_loop(controller: AgentController) -> None:
    """Modo CHAT (auto_mode off): respuesta directa sin AgentLoop ni tools."""
    controller.session._morgen.llm_client = MagicMock(
        proveedor="mock", model="mock", generate=AsyncMock(return_value=_respuesta_chat())
    )
    with patch(
        "herramientas.conversational_cli.agent_controller.AgentLoop"
    ) as mock_loop:
        result = await controller.run("hola")
    mock_loop.assert_not_called()
    assert result.texto == "hola chat"
    assert result.cost.tokens_entrada == 10
    assert controller.session.store.last_assistant_message() == "hola chat"


@pytest.mark.asyncio
async def test_chat_mode_incluye_contexto_y_goal(controller: AgentController) -> None:
    generate = AsyncMock(return_value=_respuesta_chat("ok"))
    controller.session._morgen.llm_client = MagicMock(
        proveedor="mock", model="mock", generate=generate
    )
    controller.session.set_goal("terminar el arco")
    await controller.run("hola")
    system_prompt = generate.call_args.args[0]
    assert "Objetivo de sesión: terminar el arco" in system_prompt
    assert "Modo global" in system_prompt


def test_build_session_context_incluye_goal(controller: AgentController) -> None:
    controller.session.set_goal("objetivo X")
    lineas = controller._build_session_context()
    assert any("objetivo X" in linea for linea in lineas)


def test_build_session_context_sin_goal_no_lo_menciona(controller: AgentController) -> None:
    lineas = controller._build_session_context()
    assert not any("Objetivo" in linea for linea in lineas)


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


def _mensajes_sistema(controller: AgentController) -> list[str]:
    return [
        m.content
        for m in controller.session.store
        if isinstance(m, Message) and m.role == "system"
    ]


@pytest.mark.asyncio
async def test_resume_create_container_aceptado(
    controller: AgentController, proyecto_tmp: tuple[str, Path]
) -> None:
    proyecto, tmp_path = proyecto_tmp
    controller.session.set_active_project(proyecto)
    controller.session.add_pending_confirmation(
        Confirmation(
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
    )
    await controller.resume_after_confirmation(True)
    arcos = tmp_path / "proyectos" / proyecto / "arcos"
    assert any(p.name.endswith("_genesis") for p in arcos.iterdir())
    assert any("Contenedor creado" in c for c in _mensajes_sistema(controller))


@pytest.mark.asyncio
async def test_resume_create_container_rechazado(
    controller: AgentController, proyecto_tmp: tuple[str, Path]
) -> None:
    proyecto, tmp_path = proyecto_tmp
    controller.session.set_active_project(proyecto)
    controller.session.add_pending_confirmation(
        Confirmation(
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
    )
    await controller.resume_after_confirmation(False)
    arcos = tmp_path / "proyectos" / proyecto / "arcos"
    assert not arcos.exists() or not any(
        p.name.endswith("_genesis") for p in arcos.iterdir()
    )
    assert any("descartada" in c for c in _mensajes_sistema(controller))


@pytest.mark.asyncio
async def test_resume_update_system_prompt_aceptado(
    controller: AgentController, proyecto_tmp: tuple[str, Path]
) -> None:
    proyecto, tmp_path = proyecto_tmp
    controller.session.set_active_project(proyecto)
    controller.session.add_pending_confirmation(
        Confirmation(
            tool_name="update_system_prompt",
            task_id=f"{proyecto}/system_prompt",
            preview="preview",
            arguments={"contenido": "Eres un agente de prueba."},
        )
    )
    await controller.resume_after_confirmation(True)
    ruta = tmp_path / "proyectos" / proyecto / ".agentes" / "prompts" / "agente_tui.md"
    assert ruta.read_text(encoding="utf-8") == "Eres un agente de prueba."
    assert any("System prompt actualizado" in c for c in _mensajes_sistema(controller))


@pytest.mark.asyncio
async def test_resume_update_system_prompt_rechazado(
    controller: AgentController, proyecto_tmp: tuple[str, Path]
) -> None:
    proyecto, tmp_path = proyecto_tmp
    controller.session.set_active_project(proyecto)
    controller.session.add_pending_confirmation(
        Confirmation(
            tool_name="update_system_prompt",
            task_id=f"{proyecto}/system_prompt",
            preview="preview",
            arguments={"contenido": "Eres un agente de prueba."},
        )
    )
    await controller.resume_after_confirmation(False)
    ruta = tmp_path / "proyectos" / proyecto / ".agentes" / "prompts" / "agente_tui.md"
    assert not ruta.exists()
    assert any("descartada" in c for c in _mensajes_sistema(controller))


@pytest.mark.asyncio
async def test_resume_create_arc_aceptado(
    controller: AgentController, proyecto_tmp: tuple[str, Path]
) -> None:
    """Las tools estructurales clásicas también se aplican por esta vía."""
    proyecto, tmp_path = proyecto_tmp
    controller.session.set_active_project(proyecto)
    controller.session.add_pending_confirmation(
        Confirmation(
            tool_name="create_arc",
            task_id=f"{proyecto}/arco/origines",
            preview="preview",
            arguments={"slug": "origines", "titulo": "Orígenes"},
        )
    )
    await controller.resume_after_confirmation(True)
    arcos = tmp_path / "proyectos" / proyecto / "arcos"
    assert any(p.name.endswith("_origines") for p in arcos.iterdir())
    assert any("Arco creado" in c for c in _mensajes_sistema(controller))
