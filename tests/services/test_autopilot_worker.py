"""Tests del worker de piloto automático desatendido."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from herramientas import cli as cli_mod
from herramientas import paths as paths_mod
from herramientas.providers import MockLLMClient
from herramientas.services import (
    ArtifactService,
    AutopilotHaltedError,
    AutopilotWorker,
    FlightMode,
    NotificationService,
    PatchAgent,
    StateMachine,
    Task,
    TaskRegistry,
)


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
        tmp_proyecto,
        "acto_1",
        "01",
        modo="escritura",
        descripcion="auto",
    )


@pytest.fixture
def worker(tmp_path, monkeypatch):
    state_machine = StateMachine(FlightMode.AUTO_RUNNING)
    task_registry = MagicMock()
    artifact_service = MagicMock()
    tool_registry = MagicMock()

    async def _generar(task: Task) -> Any:
        return MagicMock()

    return AutopilotWorker(
        state_machine=state_machine,
        task_registry=task_registry,
        artifact_service=artifact_service,
        tool_registry=tool_registry,
        generar_borrador=_generar,
        patch_agent=MagicMock(),
        notification_service=MagicMock(),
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
async def test_worker_emits_progress(tmp_proyecto, tarea):
    registry = TaskRegistry()
    registry.tareas = {tarea.id: tarea}
    registry.aprobar(tarea.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)
    progress_calls: list[tuple[int, int]] = []

    async def _generar(task: Task) -> FakeRespuesta:
        return FakeRespuesta("Capítulo generado")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=ArtifactService(tmp_proyecto),
        tool_registry=FakeToolRegistry(valido=True),
        generar_borrador=_generar,
        on_progress=lambda current, total: progress_calls.append((current, total)),
    )

    await worker.run()

    assert progress_calls
    assert progress_calls[0] == (0, 1)
    assert progress_calls[-1] == (1, 1)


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
    ruta_cap = paths_mod.ruta_proyecto(tmp_proyecto) / "arcos" / "acto_1" / "capitulos" / "01"
    versiones = sorted(ruta_cap.glob("texto_v*.md"))
    assert versiones
    assert "de piedra" in versiones[-1].read_text(encoding="utf-8")


def test_saldo_estimado_uses_input_and_output_rates(worker, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "testprov")
    monkeypatch.setenv("LLM_MODEL", "testmodel")
    monkeypatch.setenv("AUTOPILOT_ESTIMATED_TOKENS_PER_TASK", "5000")
    monkeypatch.setenv("AUTOPILOT_ESTIMATED_TOKENS_IN_PER_TASK", "2000")
    monkeypatch.setenv("MORGENSTERN_REASONING_RATIO_DEFAULT", "0.0")
    monkeypatch.setattr(
        "herramientas.services.cost_matrix.MATRIZ_COSTES_LLM",
        {"testprov/testmodel": {"in": 0.1, "out": 0.3}},
    )

    captured: list[float] = []

    class FakeBudgetGuard:
        def saldo_estimado_suficiente(self, coste_estimado_usd: float) -> bool:
            captured.append(coste_estimado_usd)
            return True

    monkeypatch.setattr(
        "herramientas.services.budget_guard.BudgetGuard",
        FakeBudgetGuard,
    )

    tarea = Task(
        id="t1",
        proyecto="demo",
        slugs=("acto_1", "01"),
        modo="escritura",
    )
    worker._verificar_saldo_estimado(tarea)

    assert len(captured) == 1
    expected = (2000 / 1_000_000) * 0.1 + (5000 / 1_000_000) * 0.3
    assert captured[0] == pytest.approx(expected)


def test_saldo_estimado_incluye_razonamiento(worker, monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_PROVIDER", "testprov")
    monkeypatch.setenv("LLM_MODEL", "testmodel")
    monkeypatch.setenv("AUTOPILOT_ESTIMATED_TOKENS_PER_TASK", "4000")
    monkeypatch.setenv("AUTOPILOT_ESTIMATED_TOKENS_IN_PER_TASK", "2000")
    monkeypatch.setenv("MORGENSTERN_TELEMETRY_FILE", str(tmp_path / "telemetry.jsonl"))
    monkeypatch.setattr(
        "herramientas.services.cost_matrix.MATRIZ_COSTES_LLM",
        {"testprov/testmodel": {"in": 0.1, "out": 0.3}},
    )

    (tmp_path / "telemetry.jsonl").write_text(
        "\n".join([
            json.dumps({"modelo": "testmodel", "tokens_out": 1000, "tokens_reasoning": 500}),
            json.dumps({"modelo": "testmodel", "tokens_out": 1000, "tokens_reasoning": 700}),
        ]),
        encoding="utf-8",
    )

    captured: list[float] = []

    class FakeBudgetGuard:
        def saldo_estimado_suficiente(self, coste_estimado_usd: float) -> bool:
            captured.append(coste_estimado_usd)
            return True

    monkeypatch.setattr("herramientas.services.budget_guard.BudgetGuard", FakeBudgetGuard)

    tarea = Task(id="t2", proyecto="demo", slugs=("a", "c"), modo="escritura")
    worker._verificar_saldo_estimado(tarea)

    ratio = (0.5 + 0.7) / 2  # 0.6
    reasoning_est = int(4000 * ratio)  # 2400
    expected = (2000 / 1_000_000) * 0.1 + ((4000 + reasoning_est) / 1_000_000) * 0.3
    assert captured[0] == pytest.approx(expected)


@pytest.mark.asyncio
async def test_autopilot_all_continues_on_project_error(tmp_path, monkeypatch):
    """morgen autopilot --all sigue procesando aunque un proyecto falle."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")

    proyectos_dir = tmp_path / "proyectos"
    for nombre in ("p1", "p2", "p3"):
        (proyectos_dir / nombre / ".agentes" / "memoria").mkdir(parents=True)

    class FakeTaskRegistry:
        def __init__(self, proyecto: str) -> None:
            self.proyecto = proyecto

        def cargar(self) -> None:
            pass

        def pendientes_aprobadas(self) -> list[Task]:
            return [Task("t", self.proyecto, ("a", "c"), "escritura")]

        def listar(self) -> list[Task]:
            return []

    monkeypatch.setattr(cli_mod, "TaskRegistry", FakeTaskRegistry)

    ejecutados: list[str] = []

    async def _run_autopilot(proyecto: str, args: argparse.Namespace) -> int:
        ejecutados.append(proyecto)
        if proyecto == "p2":
            raise RuntimeError("boom")
        return 0

    monkeypatch.setattr(cli_mod, "_run_autopilot_for_project", _run_autopilot)

    args = argparse.Namespace(
        all=True,
        resume=False,
        max_global_concurrency=1,
    )
    codigo = await cli_mod._cmd_autopilot_all(args)

    assert set(ejecutados) == {"p1", "p2", "p3"}
    assert codigo == 1


@pytest.mark.asyncio
async def test_worker_usa_aacquire_y_no_bloquea_el_loop(tmp_proyecto, tarea, monkeypatch):
    """El lock de nivel se adquiere con aacquire (async), nunca con acquire sync."""
    import asyncio
    from contextlib import asynccontextmanager

    registry = TaskRegistry()
    registry.tareas = {tarea.id: tarea}
    registry.aprobar(tarea.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)

    class FakeLock:
        def acquire(self):
            raise AssertionError("acquire síncrono prohibido dentro del worker")

        @asynccontextmanager
        async def aacquire(self):
            await asyncio.sleep(0)
            yield self

    monkeypatch.setattr(
        "herramientas.services.autopilot_worker.lock_nivel",
        lambda proyecto, *slugs, **kwargs: FakeLock(),
    )

    async def _generar(task: Task) -> FakeRespuesta:
        await asyncio.sleep(0.05)
        return FakeRespuesta("Capítulo generado")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=ArtifactService(tmp_proyecto),
        tool_registry=FakeToolRegistry(valido=True),
        generar_borrador=_generar,
    )

    ticks = 0
    detener = asyncio.Event()

    async def ticker() -> None:
        nonlocal ticks
        while not detener.is_set():
            await asyncio.sleep(0.005)
            ticks += 1

    tarea_ticker = asyncio.ensure_future(ticker())
    await worker.run()
    detener.set()
    await tarea_ticker

    assert ticks > 1  # el event loop siguió vivo mientras el worker procesaba
    assert registry.tareas[tarea.id].status.value == "completed"


@pytest.mark.asyncio
async def test_worker_halt_cancela_tareas_pendientes_del_lote(tmp_proyecto):
    """Ante un freno de emergencia, la tarea hermana se cancela y no aplica artefacto."""
    import asyncio

    registry = TaskRegistry()
    t1 = registry.agregar(tmp_proyecto, "acto_1", "01", modo="escritura")
    t2 = registry.agregar(tmp_proyecto, "acto_1", "02", modo="escritura")
    registry.aprobar(t1.id)
    registry.aprobar(t2.id)
    sm = StateMachine(FlightMode.AUTO_RUNNING)

    class SlowAuditToolRegistry:
        async def execute(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
            await asyncio.sleep(5)  # auditoría lenta: la tarea sigue viva al halt
            return {"ok": True, "resultado": {"valido": True, "estado": {}}}

    async def _generar(task: Task) -> FakeRespuesta:
        if task.slugs[-1] == "01":
            raise RuntimeError("API caída")
        return FakeRespuesta("Capítulo generado")

    worker = AutopilotWorker(
        state_machine=sm,
        task_registry=registry,
        artifact_service=ArtifactService(tmp_proyecto),
        tool_registry=SlowAuditToolRegistry(),
        generar_borrador=_generar,
        max_intentos=1,
        max_concurrency=2,
    )

    with pytest.raises(AutopilotHaltedError):
        await worker.run()

    assert sm.modo_actual == FlightMode.AUTO_HALTED
    tarea_cancelada = registry.tareas[t2.id]
    assert tarea_cancelada.status.value == "failed"
    assert tarea_cancelada.metadata.get("razon_fallo") == "sesion_interrumpida"

    # La tarea cancelada nunca aplicó su artefacto al nivel hoja.
    ruta_cap2 = (
        paths_mod.ruta_proyecto(tmp_proyecto) / "arcos" / "acto_1" / "capitulos" / "02"
    )
    versiones = list(ruta_cap2.glob("texto_v*.md")) if ruta_cap2.exists() else []
    assert versiones == []
