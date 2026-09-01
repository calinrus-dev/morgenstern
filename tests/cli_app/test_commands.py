"""Tests para el registro de comandos del CLI."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from herramientas.cli_app.commands import (
    COMMANDS,
    cmd_aceptar,
    cmd_denegar,
    cmd_help,
    cmd_info,
    cmd_inyectar,
    cmd_modelo,
    cmd_plan,
)
from herramientas.services import FlightMode


class MockSession:
    def __init__(self) -> None:
        self.active_project: str | None = "demo"
        self.active_node: Any = SimpleNamespace(
            tipo="obra", proyecto="demo", arco=None, capitulo=None, ruta=Path("/tmp/demo")
        )
        self.chat_history: list[dict[str, Any]] = []
        self.chat_session = "default"
        self.state_machine = SimpleNamespace(
            modo=FlightMode.MANUAL,
            transicionar=lambda _m: None,
            es=lambda m: m == FlightMode.MANUAL,
        )
        self.llm_client: Any = SimpleNamespace(proveedor="mock", model="mock-model")
        self.pending_confirmation: dict[str, Any] | None = None
        self.context_shield: Any = SimpleNamespace(umbral=100000, tokens_usados=lambda _msg: 42)

    def change_llm(self, proveedor: str | None, modelo: str | None) -> None:
        self.llm_client = SimpleNamespace(
            proveedor=proveedor or "mock", model=modelo or "mock-model"
        )


class MockView:
    def __init__(self) -> None:
        self.logs: list[tuple[str, str | None]] = []
        self.notifications: list[tuple[str, str]] = []
        self.printed: list[str] = []

    def log(self, mensaje: str, *, style: str | None = None) -> None:
        self.logs.append((mensaje, style))

    def log_ok(self, mensaje: str) -> None:
        self.logs.append((mensaje, "ok"))

    def log_fail(self, mensaje: str) -> None:
        self.logs.append((mensaje, "fail"))

    def log_phase(self, fase: int | str, total: int, mensaje: str) -> None:
        self.logs.append((f"FASE {fase}/{total} {mensaje}", None))

    def notify(self, mensaje: str, *, severity: str = "info") -> None:
        self.notifications.append((mensaje, severity))

    def print_text(self, texto: str) -> None:
        self.printed.append(texto)

    def print_markdown(self, texto: str) -> None:
        self.printed.append(texto)

    def spinner(self, text: str = "Procesando...") -> Any:
        class _FakeSpinner:
            def start(self) -> None:
                pass

            async def stop(self) -> None:
                pass

        return _FakeSpinner()


@pytest.fixture
def session() -> MockSession:
    return MockSession()


@pytest.fixture
def view() -> MockView:
    return MockView()


@pytest.mark.asyncio
async def test_comandos_tienen_handler_y_descripcion() -> None:
    for name, cmd in COMMANDS.items():
        assert cmd.name == name
        assert cmd.description
        assert callable(cmd.handler)


@pytest.mark.asyncio
async def test_cmd_help(session: MockSession, view: MockView) -> None:
    await cmd_help(session, [], view)
    assert view.printed or view.logs


@pytest.mark.asyncio
async def test_cmd_info(session: MockSession, view: MockView) -> None:
    await cmd_info(session, [], view)
    assert any("MORGENSTERN" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_modelo_muestra_actual(session: MockSession, view: MockView) -> None:
    await cmd_modelo(session, [], view)
    assert any("mock" in msg for msg, _ in view.logs)


@pytest.mark.asyncio
async def test_cmd_modelo_cambia_config(session: MockSession, view: MockView) -> None:
    with patch.object(session, "change_llm") as mock_change:
        await cmd_modelo(session, ["kimi", "kimi-k2.5"], view)
    mock_change.assert_called_once_with("kimi", "kimi-k2.5")


def test_requisitos_capitulo() -> None:
    capitulo_cmds = {n for n, c in COMMANDS.items() if c.requires == "capitulo"}
    assert "redactar" in capitulo_cmds
    assert "auditar" in capitulo_cmds
    assert "validar" in capitulo_cmds


def test_requisitos_proyecto() -> None:
    proyecto_cmds = {n for n, c in COMMANDS.items() if c.requires == "proyecto"}
    assert "compilar" in proyecto_cmds
    assert "status" in proyecto_cmds
    assert "artefactos" in proyecto_cmds


@pytest.mark.asyncio
async def test_cmd_aceptar_usa_pending_confirmation(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {"task_id": "t_xxx", "preview": ""}
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_cls:
        mock_cls.return_value.aplicar.return_value = Path("texto_v002.md")
        await cmd_aceptar(session, [], view)
    mock_cls.return_value.aplicar.assert_called_once_with("t_xxx")
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_denegar_usa_pending_confirmation(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {"task_id": "t_xxx", "preview": ""}
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_cls:
        await cmd_denegar(session, [], view)
    mock_cls.return_value.rechazar.assert_called_once_with("t_xxx")
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_info_sin_nodo(session: MockSession, view: MockView) -> None:
    session.active_node = None
    await cmd_info(session, [], view)
    assert any("ninguno" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_inyectar_requiere_feedback(session: MockSession, view: MockView) -> None:
    session.active_node = SimpleNamespace(
        tipo="capitulo", proyecto="demo", arco="001_arco", capitulo="001_cap", ruta=Path("/tmp")
    )
    await cmd_inyectar(session, [], view)
    assert any("Uso" in n for n, _ in view.notifications)


@pytest.mark.asyncio
async def test_cmd_plan_advierte_tareas_existentes(session: MockSession, view: MockView) -> None:
    session.task_registry = SimpleNamespace(
        listar=lambda: [SimpleNamespace(id="t1")],
        limpiar=lambda: None,
        agregar=lambda **kwargs: SimpleNamespace(id="t2"),
    )
    await cmd_plan(session, ["nuevo plan"], view)
    assert any("--force" in n for n, _ in view.notifications)
