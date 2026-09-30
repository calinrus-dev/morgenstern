"""Fixtures compartidas para tests del paquete de comandos."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from herramientas.services import FlightMode


class MockSession:
    def __init__(self, tmp_path: Path | None = None) -> None:
        self.active_project: str | None = "demo"
        self.active_node: Any = SimpleNamespace(
            tipo="obra",
            proyecto="demo",
            arco=None,
            capitulo=None,
            ruta=(tmp_path or Path.cwd()) / "proyectos" / "demo",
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
        self.archivo_adjunto: tuple[str, str] | None = None
        self._running = True
        self._save_called = False
        self.task_registry: Any = SimpleNamespace(
            listar=lambda: [],
            pendientes_aprobadas=lambda: [],
            limpiar=lambda: None,
            agregar=lambda **kwargs: SimpleNamespace(
                id="t1",
                status=SimpleNamespace(value="pending"),
                **kwargs,
            ),
            aprobar=lambda _tid: None,
            marcar_fallida=lambda _tid: None,
        )

    def change_llm(self, proveedor: str | None, modelo: str | None) -> None:
        self.llm_client = SimpleNamespace(
            proveedor=proveedor or "mock",
            model=modelo or "mock-model",
        )

    def set_active_project(self, proyecto: str) -> None:
        self.active_project = proyecto

    def set_active_node(self, nodo: Any) -> None:
        self.active_node = nodo

    def save_chat(self) -> None:
        self._save_called = True


class MockView:
    def __init__(self) -> None:
        self.logs: list[tuple[str, str | None]] = []
        self.notifications: list[tuple[str, str]] = []
        self.printed: list[str] = []
        self.cleared = False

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

    def clear(self) -> None:
        self.cleared = True

    def spinner(self, text: str = "Procesando...") -> Any:
        del text

        class _FakeSpinner:
            def start(self) -> None:
                pass

            async def stop(self) -> None:
                pass

        return _FakeSpinner()


@pytest.fixture
def session(tmp_path: Path) -> MockSession:
    return MockSession(tmp_path)


@pytest.fixture
def view() -> MockView:
    return MockView()
