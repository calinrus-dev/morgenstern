"""Tests del parseo robusto de veredictos, locks y API pública del orquestador."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from herramientas import orquestador as orq_mod
from herramientas import paths as paths_mod
from herramientas.orquestador import MotorMorgenstern, TareaProduccion
from herramientas.providers import RespuestaLLM
from herramientas.services.lock_manager import lock_nivel


class TestVeredictoAprobado:
    @pytest.mark.parametrize(
        "texto",
        ["APROBADO", "aprobado con notas menores", "Aprobado.\nBuen ritmo."],
    )
    def test_aprobado(self, texto: str) -> None:
        assert MotorMorgenstern._veredicto_aprobado(texto)

    @pytest.mark.parametrize(
        "texto",
        [
            "NO APROBADO",
            "No aprobado por inconsistencias de canon",
            "RECHAZADO",
            "Rechazado: ver fallos",
            "sin veredicto claro",
        ],
    )
    def test_no_aprobado(self, texto: str) -> None:
        assert not MotorMorgenstern._veredicto_aprobado(texto)


@pytest.mark.asyncio
async def test_ciclo_no_aprobado_nunca_cuenta_como_exito(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """'NO APROBADO' no debe romper el bucle como si fuera aprobación."""
    motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")

    async def mock_llamar(prompt: str, agente: str) -> RespuestaLLM:
        if agente == "redactor":
            return RespuestaLLM("Texto", 1, 1, "mock")
        if agente == "auditor_narrativo":
            return RespuestaLLM("NO APROBADO: falla el canon", 1, 1, "mock")
        return RespuestaLLM("APROBADO", 1, 1, "mock")

    monkeypatch.setattr(motor, "llamar_api_llm", mock_llamar)
    resultado = await motor.procesar_ciclo_capitulo("p", "a", "c", "ctx")
    assert resultado is None  # encalla: nunca hubo aprobación real


@pytest.mark.asyncio
async def test_feedback_elimina_rechazado_case_insensitive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    motor = MotorMorgenstern(num_workers=1, proveedor_llm="mock")
    prompts_redactor: list[str] = []

    async def mock_llamar(prompt: str, agente: str) -> RespuestaLLM:
        if agente == "redactor":
            prompts_redactor.append(prompt)
            return RespuestaLLM("Texto", 1, 1, "mock")
        if agente == "auditor_narrativo":
            if len(prompts_redactor) == 1:
                return RespuestaLLM("Rechazado: corrige el ritmo", 1, 1, "mock")
            return RespuestaLLM("APROBADO", 1, 1, "mock")
        return RespuestaLLM("APROBADO", 1, 1, "mock")

    monkeypatch.setattr(motor, "llamar_api_llm", mock_llamar)
    resultado = await motor.procesar_ciclo_capitulo("p", "a", "c", "ctx")
    assert resultado is not None
    assert len(prompts_redactor) == 2
    assert "corrige el ritmo" in prompts_redactor[1]
    assert "Rechazado" not in prompts_redactor[1]
    assert "RECHAZADO" not in prompts_redactor[1]


def test_metodo_publico_procesar_capitulo() -> None:
    """ApplicationService solo debe depender de la API pública del motor."""
    assert callable(MotorMorgenstern.procesar_capitulo)
    assert MotorMorgenstern._procesar_capitulo is MotorMorgenstern.procesar_capitulo


@pytest.mark.asyncio
async def test_redactar_capitulo_usa_api_publica_del_motor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from herramientas.services.application_service import ApplicationService

    llamadas: list[tuple[tuple, dict]] = []

    class FakeMotor:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def procesar_capitulo(self, *args: object, **kwargs: object) -> None:
            llamadas.append((args, kwargs))

    monkeypatch.setattr("herramientas.orquestador.MotorMorgenstern", FakeMotor)
    app = ApplicationService.__new__(ApplicationService)
    app.proyecto = "demo"
    await app.redactar_capitulo("001_arco", "001_cap")
    assert llamadas
    assert llamadas[0][0][:3] == ("demo", "001_arco", "001_cap")


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(orq_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    log_dir = tmp_path / "logs"
    log_dir.mkdir(parents=True)
    monkeypatch.setattr(orq_mod, "LOG_DIR", log_dir)
    (tmp_path / "proyectos" / "test").mkdir(parents=True)
    return tmp_path


@pytest.mark.asyncio
async def test_worker_omite_capitulo_ya_bloqueado(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dos tareas idénticas concurrentes: solo una procesa; la otra se omite."""
    motor = MotorMorgenstern(num_workers=2, proveedor_llm="mock")

    llamadas = 0
    started = asyncio.Event()
    release = asyncio.Event()

    async def fake_procesar(*args: object, **kwargs: object) -> None:
        nonlocal llamadas
        llamadas += 1
        started.set()
        await release.wait()

    monkeypatch.setattr(motor, "procesar_capitulo", fake_procesar)

    tareas = [TareaProduccion("test", "001_arco", "001_cap") for _ in range(2)]
    run = asyncio.create_task(motor.iniciar_linea_de_montaje(tareas))
    await asyncio.wait_for(started.wait(), timeout=5)
    await asyncio.sleep(0.05)  # margen para que el segundo worker intente el lock
    release.set()
    await run
    assert llamadas == 1


@pytest.mark.asyncio
async def test_lock_no_crea_directorio_del_capitulo(root: Path) -> None:
    """Consultar/adquirir el lock no debe crear la estructura del capítulo."""
    lock = MotorMorgenstern._lock_capitulo("test", "001_arco", "001_cap")
    async with lock.aacquire(task_id="t"):
        pass
    assert not (root / "proyectos" / "test" / "arcos").exists()


def test_lock_huerfano_de_pid_muerto_se_limpia(root: Path) -> None:
    """Un lock con metadatos de un PID inexistente se invalida y permite reintento."""
    lock = lock_nivel("test", "001_arco", "001_cap", timeout=0.0)
    lock._ensure_dir()
    lock._meta_path.write_text(
        json.dumps({"pid": -1, "created_at": "2020-01-01T00:00:00+00:00", "task_id": None}),
        encoding="utf-8",
    )
    assert lock._limpiar_si_huerfano() is True
    assert not lock.lock_path.exists()
    assert not lock._meta_path.exists()
