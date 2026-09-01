"""Tests de contrato del paquete tooling."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.services import TaskRegistry
from herramientas.services.tooling import (
    ToolRegistry,
    ToolRegistryError,
    ToolSecurityError,
)

EXPECTED_PUBLIC_METHODS = {
    "schema",
    "execute",
    "obtener_esquema_herramientas_openai",
    "obtener_esquema_herramientas_anthropic",
    "renderizar_esquema",
}


@pytest.fixture
def registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ToolRegistry:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return ToolRegistry(
        proyecto="test_api",
        task_registry=TaskRegistry(ruta_persistencia=tmp_path / "tareas.json"),
    )


def test_tooling_exports_classes() -> None:
    assert ToolRegistry is not None
    assert issubclass(ToolSecurityError, ToolRegistryError)


def test_tool_registry_has_expected_public_methods() -> None:
    public = {
        name
        for name, _ in inspect.getmembers(ToolRegistry, predicate=inspect.isfunction)
        if not name.startswith("_")
    }
    assert public >= EXPECTED_PUBLIC_METHODS


def test_tool_registry_exposes_security_constants() -> None:
    assert isinstance(ToolRegistry.MAX_READ_BYTES, int)
    assert isinstance(ToolRegistry.MAX_STAGING_BYTES, int)
    assert isinstance(ToolRegistry.PROHIBITED_SUFFIXES, tuple)


def test_tool_registry_schema_contains_core_tools(registry: ToolRegistry) -> None:
    nombres = {h["nombre"] for h in registry.schema()}
    assert {"read", "create_artifact", "edit_staging", "audit", "plan", "search_lore"} <= nombres


def test_openai_schema_is_list_of_functions(registry: ToolRegistry) -> None:
    schema = registry.obtener_esquema_herramientas_openai()
    assert isinstance(schema, list)
    assert all(item["type"] == "function" for item in schema)
    assert {item["function"]["name"] for item in schema} == {
        h["nombre"] for h in registry.schema()
    }


def test_anthropic_schema_matches_internal(registry: ToolRegistry) -> None:
    interno = registry.schema()
    anthropic = registry.obtener_esquema_herramientas_anthropic()
    assert {h["name"] for h in anthropic} == {h["nombre"] for h in interno}
