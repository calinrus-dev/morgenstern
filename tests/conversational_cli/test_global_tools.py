"""Tests del registro de herramientas globales del CLI conversacional."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from herramientas.conversational_cli.global_tools import GlobalToolRegistry
from herramientas.services.models import HumanConfirmationRequiredError


@pytest.fixture
def mock_session() -> MagicMock:
    return MagicMock()


@pytest.fixture
def registry(mock_session: MagicMock) -> GlobalToolRegistry:
    return GlobalToolRegistry(session=mock_session)


def test_schema_contains_global_tools(registry: GlobalToolRegistry) -> None:
    nombres = {h["nombre"] for h in registry.schema()}
    assert "list_projects" in nombres
    assert "init_project" in nombres
    assert "open_project" in nombres
    assert "list_schemas" in nombres
    assert "list_models" in nombres
    assert "set_model" in nombres


def test_renderizar_esquema_includes_all_tools(registry: GlobalToolRegistry) -> None:
    texto = registry.renderizar_esquema()
    assert "list_projects" in texto
    assert "init_project" in texto


def test_list_projects(registry: GlobalToolRegistry) -> None:
    with patch(
        "herramientas.conversational_cli.global_tools.ApplicationService.listar_proyectos",
        return_value=[MagicMock(name="demo"), MagicMock(name="test")],
    ):
        result = registry._tool_list_projects()
    assert "demo" in result
    assert "test" in result


def test_open_project_existing(registry: GlobalToolRegistry) -> None:
    with patch(
        "herramientas.conversational_cli.global_tools.paths_mod.ruta_proyecto",
        return_value=MagicMock(exists=lambda: True),
    ):
        result = registry._tool_open_project("demo")
    assert "activo" in result.lower()
    registry.session.set_active_project.assert_called_once_with("demo")


def test_open_project_missing(registry: GlobalToolRegistry) -> None:
    with patch(
        "herramientas.conversational_cli.global_tools.paths_mod.ruta_proyecto",
        return_value=MagicMock(exists=lambda: False),
    ):
        result = registry._tool_open_project("missing")
    assert "no existe" in result.lower()
    registry.session.set_active_project.assert_not_called()


def test_list_schemas(registry: GlobalToolRegistry) -> None:
    result = registry._tool_list_schemas()
    assert "novela" in result
    assert "manual_tecnico" in result


def test_list_models_all(registry: GlobalToolRegistry) -> None:
    result = registry._tool_list_models()
    assert "kimi" in result
    assert "openai" in result


def test_list_models_provider(registry: GlobalToolRegistry) -> None:
    result = registry._tool_list_models("kimi")
    assert "kimi-k2" in result or "moonshot" in result


def test_set_model(registry: GlobalToolRegistry) -> None:
    registry.session.llm_client = MagicMock(proveedor="kimi", model="kimi-k2")
    result = registry._tool_set_model("kimi", "kimi-k2")
    registry.session.change_llm.assert_called_once_with("kimi", "kimi-k2")
    assert "kimi" in result


@pytest.mark.asyncio
async def test_init_project_raises_confirmation(
    registry: GlobalToolRegistry,
) -> None:
    with patch(
        "herramientas.conversational_cli.global_tools.StructureService"
    ) as mock_structure:
        mock_structure.return_value.preview_init_project.return_value = "preview"
        with pytest.raises(HumanConfirmationRequiredError) as exc_info:
            await registry._tool_init_project(slug="mi_obra")
    assert exc_info.value.tool_name == "init_project"
    assert exc_info.value.task_id == "mi_obra"


@pytest.mark.asyncio
async def test_execute_unknown_tool(registry: GlobalToolRegistry) -> None:
    result = await registry.execute("unknown", {})
    assert result["ok"] is False
    assert "desconocida" in result["error"]


@pytest.mark.asyncio
async def test_execute_missing_required(registry: GlobalToolRegistry) -> None:
    result = await registry.execute("open_project", {})
    assert result["ok"] is False
    assert "slug" in result["error"]


def test_openai_schema(registry: GlobalToolRegistry) -> None:
    esquema = registry.obtener_esquema_herramientas_openai()
    assert any(h["function"]["name"] == "list_projects" for h in esquema)


def test_anthropic_schema(registry: GlobalToolRegistry) -> None:
    esquema = registry.obtener_esquema_herramientas_anthropic()
    assert any(h["name"] == "init_project" for h in esquema)
