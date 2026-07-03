"""Tests del worker de piloto automático desatendido."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from herramientas import paths as paths_mod
from herramientas.api_client import MockLLMClient
from herramientas.services import (
    ArtifactService,
    AutopilotHaltedError,
    AutopilotWorker,
    FlightMode,
    NotificationService,
    PatchAgent,
    StateMachine,
    TaskRegistry,
)
from herramientas.services.models import Task


class FakeRespuesta:
    def __init__(self, texto: str, tokens_in: int = 10, tokens_out: int = 10):
        self.texto = texto
        self.tokens_entrada = tokens_in
        self.tokens_salida = tokens_out


class FakeToolRegistry:
    def __init__(self, valido: bool = True):
        self.valido = valido
        self.calls: list[dict[str, Any]] = []

    async def execute(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        self.calls.append({"nombre": nombre, "argumentos": argumentos})
        return {"ok": True, "resultado": {"valido": self.valido, "estado": {}}}


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    proyecto = "test_ip"
    ruta_proyecto = paths_mod.ruta_proyecto(proyecto)
    (ruta_proyecto / "arcos" / "acto_1" / "capitulos" / "01").mkdir(parents=True)
    return proyecto


@pytest.fixture
def tarea(tmp_proyecto):
    registry = TaskRegistry()
    return registry.agregar(
        proyecto=tmp_proyecto,
        arco="acto_1",
        capitulo="01",
        modo="escritura",
        descripcion="auto",
    )


@pytest.mark.asyncio
async def test_worker_completa_tarea_aprobada(tmp_proyecto, tarea):
    registry = TaskRegistry()
    registry.tareas = {tarea.id: tarea}
    registry.aprobar(tarea.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)
    artifact_service = ArtifactService(tmp_proyecto)
    tool_registry = FakeToolRegistry(valido=True)

    async def _generar(task: Task) -> FakeRespuesta:
        return FakeRespuesta("Capítulo generado")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=artifact_service,
        tool_registry=tool_registry,
        generar_borrador=_generar,
    )

    await worker.run()

    assert sm.modo_actual == FlightMode.MANUAL
    assert registry.tareas[tarea.id].status.value == "completed"
    assert len(artifact_service.listar_artefactos()) == 0  # aplicado y limpiado


@pytest.mark.asyncio
async def test_worker_se_detiene_si_no_hay_tareas(tmp_proyecto):
    registry = TaskRegistry()
    sm = StateMachine(FlightMode.AUTO_RUNNING)

    async def _generar(task: Task) -> FakeRespuesta:
        return FakeRespuesta("x")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=ArtifactService(tmp_proyecto),
        tool_registry=FakeToolRegistry(),
        generar_borrador=_generar,
    )

    await worker.run()

    assert sm.modo_actual == FlightMode.MANUAL


@pytest.mark.asyncio
async def test_worker_halted_tras_fallos_de_auditoria(tmp_proyecto, tarea):
    registry = TaskRegistry()
    registry.tareas = {tarea.id: tarea}
    registry.aprobar(tarea.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)

    async def _generar(task: Task) -> FakeRespuesta:
        return FakeRespuesta("Capítulo generado")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=ArtifactService(tmp_proyecto),
        tool_registry=FakeToolRegistry(valido=False),
        generar_borrador=_generar,
        max_intentos=3,
    )

    with pytest.raises(AutopilotHaltedError):
        await worker.run()

    assert sm.modo_actual == FlightMode.AUTO_HALTED
    assert registry.tareas[tarea.id].status.value == "failed"


@pytest.mark.asyncio
async def test_worker_halted_ante_excepcion_generacion(tmp_proyecto, tarea):
    registry = TaskRegistry()
    registry.tareas = {tarea.id: tarea}
    registry.aprobar(tarea.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)

    async def boom(task: Task) -> FakeRespuesta:
        raise RuntimeError("API caída")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=ArtifactService(tmp_proyecto),
        tool_registry=FakeToolRegistry(),
        generar_borrador=boom,
    )

    with pytest.raises(AutopilotHaltedError):
        await worker.run()

    assert sm.modo_actual == FlightMode.AUTO_HALTED
    assert registry.tareas[tarea.id].status.value == "failed"
    assert "API caída" in sm.razon_halt


class CaptureNotificationBackend:
    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []

    async def send(self, payload: dict[str, Any]) -> None:
        self.payloads.append(payload)


@pytest.mark.asyncio
async def test_worker_notifica_al_halted_por_auditoria(tmp_proyecto, tarea):
    backend = CaptureNotificationBackend()
    registry = TaskRegistry()
    registry.tareas = {tarea.id: tarea}
    registry.aprobar(tarea.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)

    async def _generar(task: Task) -> FakeRespuesta:
        return FakeRespuesta("Capítulo generado")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=ArtifactService(tmp_proyecto),
        tool_registry=FakeToolRegistry(valido=False),
        generar_borrador=_generar,
        max_intentos=3,
        notification_service=NotificationService(backend=backend),
    )

    with pytest.raises(AutopilotHaltedError):
        await worker.run()

    assert len(backend.payloads) == 1
    assert backend.payloads[0]["evento"] == "AUTO_HALTED"
    assert backend.payloads[0]["proyecto"] == tmp_proyecto
    assert backend.payloads[0]["arco"] == "acto_1"
    assert backend.payloads[0]["capitulo"] == "01"


@pytest.mark.asyncio
async def test_worker_notifica_al_halted_por_excepcion(tmp_proyecto, tarea):
    backend = CaptureNotificationBackend()
    registry = TaskRegistry()
    registry.tareas = {tarea.id: tarea}
    registry.aprobar(tarea.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)

    async def boom(task: Task) -> FakeRespuesta:
        raise RuntimeError("API caída")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=ArtifactService(tmp_proyecto),
        tool_registry=FakeToolRegistry(),
        generar_borrador=boom,
        max_intentos=1,
        notification_service=NotificationService(backend=backend),
    )

    with pytest.raises(AutopilotHaltedError):
        await worker.run()

    assert len(backend.payloads) == 1
    assert backend.payloads[0]["evento"] == "AUTO_HALTED"
    assert "API caída" in backend.payloads[0]["razon"]


class ToggleToolRegistry:
    """Auditoría falsa que rechaza la primera vez y aprueba la segunda."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self._count = 0

    async def execute(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        self.calls.append({"nombre": nombre, "argumentos": argumentos})
        if nombre == "audit":
            self._count += 1
            valido = self._count > 1
            fallos: list[str] = [] if valido else ["el material del castillo no es creíble"]
            return {"ok": True, "resultado": {"valido": valido, "estado": {}, "fallos": fallos}}
        return {"ok": True, "resultado": {}}


@pytest.mark.asyncio
async def test_worker_primer_rechazo_se_cura_con_parche(tmp_proyecto, tarea):
    registry = TaskRegistry()
    registry.tareas = {tarea.id: tarea}
    registry.aprobar(tarea.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)
    artifact_service = ArtifactService(tmp_proyecto)

    async def _generar(task: Task) -> FakeRespuesta:
        return FakeRespuesta("El castillo era de cartón y se derrumbó.")

    parche_json = json.dumps(
        {
            "ubicacion": "de cartón",
            "reemplazo": "de piedra",
            "justificacion": "Los castillos de cartón no son creíbles.",
        }
    )
    patch_agent = PatchAgent(MockLLMClient(respuesta_fija=parche_json))
    tool_registry = ToggleToolRegistry()

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=artifact_service,
        tool_registry=tool_registry,
        generar_borrador=_generar,
        patch_agent=patch_agent,
    )

    await worker.run()

    assert sm.modo_actual == FlightMode.MANUAL
    assert registry.tareas[tarea.id].status.value == "completed"
    assert len(tool_registry.calls) >= 2
    assert artifact_service.listar_artefactos() == []
    # La versión aplicada debe contener el texto corregido por el parche.
    ruta_cap = (
        paths_mod.ruta_proyecto(tmp_proyecto)
        / "arcos"
        / "acto_1"
        / "capitulos"
        / "01"
    )
    versiones = sorted(ruta_cap.glob("texto_v*.md"))
    assert versiones
    assert "de piedra" in versiones[-1].read_text(encoding="utf-8")
