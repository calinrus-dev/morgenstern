"""Tests de seguridad de la jaula: rechazo de slugs con path traversal."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.services import ArtifactService, TaskRegistry
from herramientas.services.artifact_service import ArtifactServiceError
from herramientas.services.tooling.errors import ToolRegistryError
from herramientas.services.tooling.executor_audit import tool_audit
from herramientas.services.tooling.executor_plan import tool_plan
from herramientas.services.tooling.executor_write import tool_create_artifact

SLUGS_MALICIOSOS = ["..", "../fuera", "a/b", "a\\b", "..\\..\\fuera"]


@pytest.fixture
def task_registry(tmp_path: Path) -> TaskRegistry:
    return TaskRegistry(ruta_persistencia=tmp_path / "tareas.json")


# ---------------------------------------------------------------------------
# create_artifact
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("slug_malo", SLUGS_MALICIOSOS)
async def test_create_artifact_rechaza_slug_traversal(slug_malo: str) -> None:
    svc = ArtifactService("proyecto_test")
    with pytest.raises(ToolRegistryError):
        await tool_create_artifact(
            slugs=["001_arco", slug_malo],
            tipo="redaccion",
            contenido="Texto.",
            proyecto="proyecto_test",
            artifact_service=svc,
        )


@pytest.mark.asyncio
async def test_create_artifact_rechaza_legacy_arco_traversal() -> None:
    svc = ArtifactService("proyecto_test")
    with pytest.raises(ToolRegistryError):
        await tool_create_artifact(
            tipo="redaccion",
            contenido="Texto.",
            proyecto="proyecto_test",
            artifact_service=svc,
            arco="../../../fuera",
            capitulo="001_cap",
        )


@pytest.mark.asyncio
async def test_create_artifact_rechaza_contenido_gigante() -> None:
    svc = ArtifactService("proyecto_test")
    contenido = "x" * (500_000 + 1)
    with pytest.raises(ToolRegistryError, match="tamaño máximo"):
        await tool_create_artifact(
            slugs=["001_arco", "001_cap"],
            tipo="redaccion",
            contenido=contenido,
            proyecto="proyecto_test",
            artifact_service=svc,
        )


# ---------------------------------------------------------------------------
# ArtifactService (defensa en profundidad)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("slug_malo", SLUGS_MALICIOSOS)
def test_artifact_service_rechaza_slug_traversal(slug_malo: str) -> None:
    svc = ArtifactService("proyecto_test")
    with pytest.raises(ArtifactServiceError, match="Slug inválido"):
        svc.crear_artefacto("001_arco", slug_malo, tipo="redaccion", contenido="Texto.")


# ---------------------------------------------------------------------------
# plan
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("slug_malo", SLUGS_MALICIOSOS)
def test_plan_agregar_rechaza_slug_traversal(
    task_registry: TaskRegistry, slug_malo: str
) -> None:
    with pytest.raises(ToolRegistryError):
        tool_plan(
            "agregar",
            {"slugs": ["acto_1", slug_malo], "modo": "escritura"},
            "test",
            task_registry,
        )


def test_plan_agregar_rechaza_proyecto_traversal(task_registry: TaskRegistry) -> None:
    with pytest.raises(ToolRegistryError):
        tool_plan(
            "agregar",
            {"slugs": ["acto_1", "01"], "proyecto": "../otro_proyecto"},
            "test",
            task_registry,
        )


def test_plan_agregar_rechaza_legacy_arco_traversal(task_registry: TaskRegistry) -> None:
    with pytest.raises(ToolRegistryError):
        tool_plan(
            "agregar",
            {"arco": "../fuera", "capitulo": "01"},
            "test",
            task_registry,
        )


# ---------------------------------------------------------------------------
# audit
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("slug_malo", SLUGS_MALICIOSOS)
async def test_audit_rechaza_slug_traversal(slug_malo: str) -> None:
    with pytest.raises(ToolRegistryError):
        await tool_audit("proyecto_test", "001_arco", slug_malo)


@pytest.mark.asyncio
async def test_audit_rechaza_proyecto_traversal() -> None:
    with pytest.raises(ToolRegistryError):
        await tool_audit("../otro_proyecto", "001_arco", "001_cap")
