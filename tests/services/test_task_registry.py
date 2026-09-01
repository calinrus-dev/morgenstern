"""Tests del registro de tareas."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.services import TaskRegistry, TaskStatus


@pytest.fixture
def registry(tmp_path, monkeypatch):
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return TaskRegistry(proyecto="demo")


def test_task_registry_agregar_y_aprobar():
    reg = TaskRegistry()
    tarea = reg.agregar(
        "ip", "001_arco", "001_cap", modo="escritura", descripcion="Escribir capítulo"
    )
    assert tarea.status == TaskStatus.PENDING
    reg.aprobar(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.APPROVED


def test_task_registry_pendientes_aprobadas():
    reg = TaskRegistry()
    t1 = reg.agregar("ip", "001_arco", "001_cap", modo="escritura")
    reg.agregar("ip", "001_arco", "002_cap", modo="escritura")
    reg.aprobar(t1.id)
    aprobadas = reg.pendientes_aprobadas()
    assert len(aprobadas) == 1
    assert aprobadas[0].id == t1.id


def test_task_registry_rechazar():
    reg = TaskRegistry()
    tarea = reg.agregar("ip", "001_arco", "001_cap", modo="escritura")
    reg.rechazar(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.REJECTED


def test_task_registry_marcar_completada_y_fallida():
    reg = TaskRegistry()
    tarea = reg.agregar("ip", "001_arco", "001_cap", modo="escritura")
    reg.marcar_corriendo(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.RUNNING
    reg.marcar_completada(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.COMPLETED

    tarea2 = reg.agregar("ip", "001_arco", "002_cap", modo="escritura")
    reg.marcar_fallida(tarea2.id)
    assert reg.tareas[tarea2.id].status == TaskStatus.FAILED


def test_task_registry_persistencia_jsonl(tmp_path: Path) -> None:
    ruta = tmp_path / "tareas.jsonl"
    reg = TaskRegistry(ruta_persistencia=ruta)
    t1 = reg.agregar("ip", "001_arco", "001_cap", modo="escritura")
    reg.aprobar(t1.id)
    reg.agregar("ip", "001_arco", "002_cap", modo="escritura")

    reg2 = TaskRegistry(ruta_persistencia=ruta)
    reg2.cargar()
    assert len(reg2.tareas) == 2
    assert reg2.tareas[t1.id].status == TaskStatus.APPROVED


def test_task_registry_persistencia_por_proyecto(tmp_path: Path, monkeypatch) -> None:
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    reg = TaskRegistry(proyecto="test_ip")
    t1 = reg.agregar("ip", "001_arco", "001_cap", modo="escritura")
    assert reg.ruta_persistencia == paths_mod.ruta_tareas("test_ip")
    assert reg.ruta_persistencia.exists()

    reg2 = TaskRegistry(proyecto="test_ip")
    reg2.cargar()
    assert t1.id in reg2.tareas


def test_task_registry_carga_jsonl_corrupto(tmp_path: Path) -> None:
    from herramientas.services import TaskRegistryError

    ruta = tmp_path / "tareas.jsonl"
    ruta.write_text("{no es json\n", encoding="utf-8")
    reg = TaskRegistry(ruta_persistencia=ruta)
    with pytest.raises(TaskRegistryError):
        reg.cargar()


def test_task_registry_carga_sanea_runing(tmp_path: Path) -> None:
    ruta = tmp_path / "tareas.jsonl"
    reg = TaskRegistry(ruta_persistencia=ruta)
    t1 = reg.agregar("ip", "001_arco", "001_cap", modo="escritura")
    reg.marcar_corriendo(t1.id)

    reg2 = TaskRegistry(ruta_persistencia=ruta)
    reg2.cargar()
    assert reg2.tareas[t1.id].status == TaskStatus.FAILED
    assert reg2.tareas[t1.id].metadata.get("razon_fallo") == "sesion_interrumpida"


def test_tomar_siguiente_marca_running(registry):
    tarea = registry.agregar("demo", "acto_1", "01", modo="escritura")
    registry.aprobar(tarea.id)
    tomada = registry.tomar_siguiente_tarea_aprobada()
    assert tomada is not None
    assert tomada.id == tarea.id
    assert tomada.status == TaskStatus.RUNNING
    # Recargar en una nueva instancia verifica persistencia; RUNNING se convierte en FAILED.
    registry2 = TaskRegistry(proyecto="demo")
    registry2.cargar()
    assert registry2.tareas[tarea.id].status == TaskStatus.FAILED
    assert registry2.tareas[tarea.id].metadata.get("razon_fallo") == "sesion_interrumpida"


def test_reencolar_fallidas_por_interrupcion(registry):
    tarea = registry.agregar("demo", "acto_1", "01", modo="escritura")
    tarea.status = TaskStatus.FAILED
    tarea.metadata["razon_fallo"] = "sesion_interrumpida"
    registry._guardar()

    reencoladas = registry.reencolar_fallidas_por_interrupcion()
    assert reencoladas == 1
    assert registry.tareas[tarea.id].status == TaskStatus.APPROVED
    assert "razon_fallo" not in registry.tareas[tarea.id].metadata


def test_prioridad_orden(registry):
    tarea_baja = registry.agregar("demo", "acto_1", "01", modo="escritura", prioridad=1)
    tarea_alta = registry.agregar("demo", "acto_1", "02", modo="escritura", prioridad=5)
    registry.aprobar(tarea_baja.id)
    registry.aprobar(tarea_alta.id)
    siguiente = registry.tomar_siguiente_tarea_aprobada()
    assert siguiente is not None
    assert siguiente.id == tarea_alta.id


def test_agregar_no_pisa_tareas_de_otra_instancia(registry):
    """Dos instancias cargadas a la vez no pierden tareas al encolar.

    Simula la carrera CLI headless vs. TUI: ambas instancias leen el archivo
    vacío; la segunda debe recargar bajo lock antes de guardar para no pisar
    la tarea que encoló la primera.
    """
    registry2 = TaskRegistry(proyecto="demo")
    registry2.cargar()

    t1 = registry.agregar("demo", "acto_1", "01", modo="escritura")
    t2 = registry2.agregar("demo", "acto_1", "02", modo="escritura")

    registry3 = TaskRegistry(proyecto="demo")
    registry3.cargar()
    assert t1.id in registry3.tareas
    assert t2.id in registry3.tareas


def test_agregar_concurrente_entre_hilos_no_pierde_tareas(registry):
    """Varios hilos encolando a la vez conservan todas las tareas."""
    from concurrent.futures import ThreadPoolExecutor

    instancias = [TaskRegistry(proyecto="demo") for _ in range(4)]
    for instancia in instancias:
        instancia.cargar()

    def encolar(instancia: TaskRegistry, indice: int) -> None:
        for i in range(5):
            instancia.agregar("demo", "acto_1", f"{indice}_{i}", modo="escritura")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(encolar, instancias, range(4)))

    registry_final = TaskRegistry(proyecto="demo")
    registry_final.cargar()
    assert len(registry_final.tareas) == 20
