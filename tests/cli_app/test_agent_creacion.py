"""Tests para confirmación de operaciones estructurales desde el CLI."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from herramientas.cli_app.commands import cmd_aceptar, cmd_autopilot, cmd_denegar
from herramientas.services import FlightMode


class MockSession:
    def __init__(self) -> None:
        self.active_project: str | None = "demo"
        self.active_node: Any = SimpleNamespace(
            tipo="obra", proyecto="demo", arco=None, capitulo=None, ruta=Path.cwd() / "demo"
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
        self._proyecto_activado: str | None = None

    def set_active_project(self, proyecto: str | None) -> None:
        self.active_project = proyecto
        self._proyecto_activado = proyecto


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
async def test_cmd_aceptar_init_project_crea_y_activa(
    session: MockSession, view: MockView, tmp_path, monkeypatch
) -> None:
    from herramientas import bricks

    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    session.active_project = None
    session.pending_confirmation = {
        "tool_name": "init_project",
        "task_id": "nueva_ip",
        "preview": "",
        "arguments": {"slug": "nueva_ip", "nombre": "Nueva IP"},
    }
    await cmd_aceptar(session, [], view)
    assert (tmp_path / "proyectos" / "nueva_ip").exists()
    assert session.active_project == "nueva_ip"
    assert session.pending_confirmation is None
    assert any("Proyecto creado" in msg for msg, _ in view.logs)


@pytest.mark.asyncio
async def test_cmd_aceptar_create_arc(
    session: MockSession, view: MockView, tmp_path, monkeypatch
) -> None:
    from herramientas import bricks

    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    (tmp_path / "proyectos" / "demo").mkdir(parents=True)
    session.pending_confirmation = {
        "tool_name": "create_arc",
        "task_id": "demo/arco/genesis",
        "preview": "",
        "arguments": {"slug": "genesis", "titulo": "Génesis", "tipo_arco": "setup"},
    }
    await cmd_aceptar(session, [], view)
    arcos = list((tmp_path / "proyectos" / "demo" / "arcos").glob("*genesis"))
    assert arcos
    assert session.pending_confirmation is None
    assert any("Arco creado" in msg for msg, _ in view.logs)


@pytest.mark.asyncio
async def test_cmd_aceptar_create_chapter(
    session: MockSession, view: MockView, tmp_path, monkeypatch
) -> None:
    from herramientas import bricks

    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    (tmp_path / "proyectos" / "demo" / "arcos" / "acto_1").mkdir(parents=True)
    session.pending_confirmation = {
        "tool_name": "create_chapter",
        "task_id": "demo/acto_1/cap/despertar",
        "preview": "",
        "arguments": {
            "arco": "acto_1",
            "slug": "despertar",
            "titulo": "El Despertar",
        },
    }
    await cmd_aceptar(session, [], view)
    caps = list(
        (tmp_path / "proyectos" / "demo" / "arcos" / "acto_1" / "capitulos").glob("*despertar")
    )
    assert caps
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_aceptar_create_character(
    session: MockSession, view: MockView, tmp_path, monkeypatch
) -> None:
    from herramientas import bricks

    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    (tmp_path / "proyectos" / "demo").mkdir(parents=True)
    session.pending_confirmation = {
        "tool_name": "create_character",
        "task_id": "demo/pj/Aleria",
        "preview": "",
        "arguments": {"nombre": "Aleria", "rol": "protagonista"},
    }
    await cmd_aceptar(session, [], view)
    pjs = list((tmp_path / "proyectos" / "demo" / "personajes").glob("*aleria"))
    assert pjs
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_denegar_estructural_limpia_pending(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {
        "tool_name": "create_arc",
        "task_id": "demo/arco/genesis",
        "preview": "",
        "arguments": {"slug": "genesis", "titulo": "Génesis"},
    }
    await cmd_denegar(session, [], view)
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_autopilot_genera_plan_y_pide_confirmacion(
    session: MockSession, view: MockView, monkeypatch
) -> None:
    from herramientas.services import AutopilotPlanner

    async def _planificar(self, objetivo: str) -> list[dict[str, Any]]:
        return [
            {
                "arco": "acto_1",
                "capitulo": "01",
                "descripcion": "Redactar escena inicial",
            }
        ]

    monkeypatch.setattr(AutopilotPlanner, "planificar", _planificar)
    await cmd_autopilot(session, ["escribir escena inicial"], view)
    assert session.pending_confirmation is not None
    assert session.pending_confirmation["tool_name"] == "autopilot"
    assert any("Plan propuesto" in t for t in view.printed)
