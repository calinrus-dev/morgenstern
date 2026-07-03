"""Tests del registro de tareas y la máquina de estados."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from herramientas.services import FlightMode, StateMachine, TaskRegistry, TaskStatus


def test_state_machine_inicia_en_manual():
    sm = StateMachine()
    assert sm.modo == FlightMode.MANUAL
    assert sm.es(FlightMode.MANUAL)


def test_state_machine_transiciona():
    sm = StateMachine()
    sm.transicionar(FlightMode.PLANNING)
    assert sm.es(FlightMode.PLANNING)
    sm.transicionar(FlightMode.AUTO_RUNNING)
    assert sm.es(FlightMode.AUTO_RUNNING)


def test_task_registry_agregar_y_aprobar():
    reg = TaskRegistry()
    tarea = reg.agregar("ip", "001_arco", "001_cap", "escritura", "Escribir capítulo")
    assert tarea.status == TaskStatus.PENDING
    reg.aprobar(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.APPROVED


def test_task_registry_pendientes_aprobadas():
    reg = TaskRegistry()
    t1 = reg.agregar("ip", "001_arco", "001_cap", "escritura")
    reg.agregar("ip", "001_arco", "002_cap", "escritura")
    reg.aprobar(t1.id)
    aprobadas = reg.pendientes_aprobadas()
    assert len(aprobadas) == 1
    assert aprobadas[0].id == t1.id


def test_task_registry_rechazar():
    reg = TaskRegistry()
    tarea = reg.agregar("ip", "001_arco", "001_cap", "escritura")
    reg.rechazar(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.REJECTED


def test_task_registry_marcar_completada_y_fallida():
    reg = TaskRegistry()
    tarea = reg.agregar("ip", "001_arco", "001_cap", "escritura")
    reg.marcar_corriendo(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.RUNNING
    reg.marcar_completada(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.COMPLETED

    tarea2 = reg.agregar("ip", "001_arco", "002_cap", "escritura")
    reg.marcar_fallida(tarea2.id)
    assert reg.tareas[tarea2.id].status == TaskStatus.FAILED


def test_task_registry_persistencia_jsonl(tmp_path: Path) -> None:
    ruta = tmp_path / "tareas.jsonl"
    reg = TaskRegistry(ruta_persistencia=ruta)
    t1 = reg.agregar("ip", "001_arco", "001_cap", "escritura")
    reg.aprobar(t1.id)
    reg.agregar("ip", "001_arco", "002_cap", "escritura")

    reg2 = TaskRegistry(ruta_persistencia=ruta)
    reg2.cargar()
    assert len(reg2.tareas) == 2
    assert reg2.tareas[t1.id].status == TaskStatus.APPROVED


def test_task_registry_persistencia_por_proyecto(tmp_path: Path, monkeypatch: Any) -> None:
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    reg = TaskRegistry(proyecto="test_ip")
    t1 = reg.agregar("ip", "001_arco", "001_cap", "escritura")
    assert reg.ruta_persistencia == paths_mod.ruta_tareas("test_ip")
    assert reg.ruta_persistencia.exists()

    reg2 = TaskRegistry(proyecto="test_ip")
    reg2.cargar()
    assert t1.id in reg2.tareas


def test_task_registry_carga_jsonl_corrupto(tmp_path: Path) -> None:
    from herramientas.services.task_registry import TaskRegistryError

    ruta = tmp_path / "tareas.jsonl"
    ruta.write_text("{no es json\n", encoding="utf-8")
    reg = TaskRegistry(ruta_persistencia=ruta)
    with pytest.raises(TaskRegistryError):
        reg.cargar()


def test_task_registry_carga_sanea_runing(tmp_path: Path) -> None:
    ruta = tmp_path / "tareas.jsonl"
    reg = TaskRegistry(ruta_persistencia=ruta)
    t1 = reg.agregar("ip", "001_arco", "001_cap", "escritura")
    reg.marcar_corriendo(t1.id)

    reg2 = TaskRegistry(ruta_persistencia=ruta)
    reg2.cargar()
    assert reg2.tareas[t1.id].status == TaskStatus.FAILED
    assert reg2.tareas[t1.id].metadata.get("razon_fallo") == "sesion_interrumpida"
