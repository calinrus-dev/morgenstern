"""Tests para el executor de plan."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.services import TaskRegistry
from herramientas.services.tooling.errors import ToolRegistryError
from herramientas.services.tooling.executor_plan import tool_plan


@pytest.fixture
def task_registry(tmp_path: Path) -> TaskRegistry:
    return TaskRegistry(ruta_persistencia=tmp_path / "tareas.json")


def test_tool_plan_agregar_con_slugs(task_registry: TaskRegistry) -> None:
    resultado = tool_plan(
        "agregar",
        {"slugs": ["acto_1", "01"], "modo": "escritura", "descripcion": "x"},
        "test",
        task_registry,
    )
    assert "Tarea agregada" in resultado


def test_tool_plan_agregar_con_arco_capitulo(task_registry: TaskRegistry) -> None:
    resultado = tool_plan(
        "agregar",
        {"arco": "acto_1", "capitulo": "01"},
        "test",
        task_registry,
    )
    assert "Tarea agregada" in resultado


def test_tool_plan_aprobar(task_registry: TaskRegistry) -> None:
    tarea = task_registry.agregar("test", "acto_1", "01", modo="escritura")
    resultado = tool_plan("aprobar", {"task_id": tarea.id}, "test", task_registry)
    assert "aprobada" in resultado


def test_tool_plan_rechazar(task_registry: TaskRegistry) -> None:
    tarea = task_registry.agregar("test", "acto_1", "01", modo="escritura")
    resultado = tool_plan("rechazar", {"task_id": tarea.id}, "test", task_registry)
    assert "rechazada" in resultado


def test_tool_plan_limpiar(task_registry: TaskRegistry) -> None:
    task_registry.agregar("test", "acto_1", "01", modo="escritura")
    resultado = tool_plan("limpiar", {}, "test", task_registry)
    assert "limpiado" in resultado
    assert len(list(task_registry.listar())) == 0


def test_tool_plan_crear(task_registry: TaskRegistry) -> None:
    resultado = tool_plan(
        "crear",
        {"slugs": ["acto_1", "01"], "modo": "escritura", "descripcion": "x"},
        "test",
        task_registry,
    )
    assert "Tarea agregada" in resultado


def test_tool_plan_listar(task_registry: TaskRegistry) -> None:
    task_registry.agregar("test", "acto_1", "01", modo="escritura")
    resultado = tool_plan("listar", {}, "test", task_registry)
    assert "Tareas registradas" in resultado
    assert "acto_1" in resultado


def test_tool_plan_listar_vacio(task_registry: TaskRegistry) -> None:
    resultado = tool_plan("listar", {}, "test", task_registry)
    assert "No hay tareas registradas" in resultado


def test_tool_plan_completar(task_registry: TaskRegistry) -> None:
    tarea = task_registry.agregar("test", "acto_1", "01", modo="escritura")
    resultado = tool_plan("completar", {"task_id": tarea.id}, "test", task_registry)
    assert "completada" in resultado
    assert task_registry.tareas[tarea.id].status.value == "completed"


def test_tool_plan_accion_desconocida(task_registry: TaskRegistry) -> None:
    with pytest.raises(ToolRegistryError, match="desconocida"):
        tool_plan("desconocida", {}, "test", task_registry)
