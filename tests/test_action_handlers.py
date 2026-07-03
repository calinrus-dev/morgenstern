"""Tests para los controladores de acciones de teclado de la TUI."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from textual.widgets import TabbedContent

from herramientas.tui.action_handlers import ActionHandlers


class MockApp:
    """Mock mínimo de MorgensternTUI para testar ActionHandlers."""

    def __init__(self) -> None:
        self.focused: str | None = None
        self.active_tab: str | None = None
        self.logs: list[str] = []
        self.notifications: list[tuple[str, dict[str, Any]]] = []
        self.active_project: str | None = "demo"
        self.active_node = SimpleNamespace(
            tipo="capitulo", proyecto="demo", arco="001_arco", capitulo="001_cap"
        )
        self._requiere_capitulo_calls: list[str] = []
        self._requiere_proyecto_calls: list[str] = []
        self._tarea_calls: list[Any] = []
        self._tabs = SimpleNamespace(active=self.active_tab)

    def _requiere_capitulo(self, accion: str) -> tuple[str, str, str] | None:
        self._requiere_capitulo_calls.append(accion)
        return ("demo", "001_arco", "001_cap")

    def _requiere_proyecto(self, accion: str) -> bool:
        self._requiere_proyecto_calls.append(accion)
        return True

    def _log(self, mensaje: str) -> None:
        self.logs.append(mensaje)

    def notify(self, mensaje: str, **kwargs: Any) -> None:
        self.notifications.append((mensaje, kwargs))

    async def _tarea_con_progreso(self, coro: Any) -> None:
        self._tarea_calls.append(coro)
        await coro

    def query_one(self, selector: Any, _type: Any = None) -> Any:
        if selector == "#command-input":
            return SimpleNamespace(focus=lambda: setattr(self, "focused", "command-input"))
        if selector is TabbedContent:
            return self._tabs
        return SimpleNamespace(active=self.active_tab)

    async def _redactar_capitulo(self, proyecto: str, arco: str, capitulo: str) -> None:
        self.logs.append(f"redactar {proyecto}/{arco}/{capitulo}")

    async def _auditar_capitulo(self, proyecto: str, arco: str, capitulo: str) -> None:
        self.logs.append(f"auditar {proyecto}/{arco}/{capitulo}")

    async def _validar_capitulo(self, proyecto: str, arco: str, capitulo: str) -> None:
        self.logs.append(f"validar {proyecto}/{arco}/{capitulo}")

    async def _compilar_proyecto(self, proyecto: str) -> None:
        self.logs.append(f"compilar {proyecto}")

    async def _renderizar_audio(self, proyecto: str) -> None:
        self.logs.append(f"audio {proyecto}")

    async def _renderizar_video(self, proyecto: str) -> None:
        self.logs.append(f"video {proyecto}")

    async def _exportar_entregables(self, proyecto: str) -> None:
        self.logs.append(f"exportar {proyecto}")

    async def _inyectar_cambios(self, proyecto: str, arco: str, capitulo: str) -> None:
        self.logs.append(f"inyectar {proyecto}/{arco}/{capitulo}")


@pytest.fixture
def mock_app() -> MockApp:
    return MockApp()


@pytest.fixture
def handlers(mock_app: MockApp) -> ActionHandlers:
    return ActionHandlers(mock_app)


def _capture_create_task() -> Any:
    """Context manager que ejecuta las tareas creadas por asyncio.create_task."""

    def _schedule_and_return(coro: Any) -> Any:
        loop = asyncio.get_running_loop()
        loop.create_task(coro)
        done = loop.create_future()
        done.set_result(None)
        return done

    return patch.object(
        asyncio,
        "create_task",
        side_effect=_schedule_and_return,
    )


def test_handlers_tienen_metodos_action(handlers: ActionHandlers) -> None:
    nombres = [name for name in dir(handlers) if name.startswith("action_")]
    assert "action_redactar" in nombres
    assert "action_auditar" in nombres
    assert "action_compilar" in nombres
    assert "action_validar" in nombres
    assert "action_audio" in nombres
    assert "action_video" in nombres
    assert "action_exportar" in nombres
    assert "action_inyectar" in nombres
    assert "action_tab" in nombres
    assert "action_focus_command" in nombres


def test_action_focus_command(handlers: ActionHandlers, mock_app: MockApp) -> None:
    handlers.action_focus_command()
    assert mock_app.focused == "command-input"


def test_action_tab(handlers: ActionHandlers, mock_app: MockApp) -> None:
    handlers.action_tab("chat")
    assert mock_app._tabs.active == "chat-tab"


@pytest.mark.asyncio
async def test_action_redactar(handlers: ActionHandlers, mock_app: MockApp) -> None:
    with _capture_create_task():
        handlers.action_redactar()
    assert "redactar" in mock_app._requiere_capitulo_calls
    assert any("Lanzando orquestador" in log for log in mock_app.logs)


@pytest.mark.asyncio
async def test_action_auditar(handlers: ActionHandlers, mock_app: MockApp) -> None:
    with _capture_create_task():
        handlers.action_auditar()
    assert "auditar" in mock_app._requiere_capitulo_calls


@pytest.mark.asyncio
async def test_action_validar(handlers: ActionHandlers, mock_app: MockApp) -> None:
    with _capture_create_task():
        handlers.action_validar()
    assert "validar" in mock_app._requiere_capitulo_calls


@pytest.mark.asyncio
async def test_action_compilar(handlers: ActionHandlers, mock_app: MockApp) -> None:
    with _capture_create_task():
        handlers.action_compilar()
    assert "compilar" in mock_app._requiere_proyecto_calls


@pytest.mark.asyncio
async def test_action_audio(handlers: ActionHandlers, mock_app: MockApp) -> None:
    with _capture_create_task():
        handlers.action_audio()
    assert "audio" in mock_app._requiere_proyecto_calls
    assert any("Renderizando audio" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_action_video(handlers: ActionHandlers, mock_app: MockApp) -> None:
    with _capture_create_task():
        handlers.action_video()
    assert "video" in mock_app._requiere_proyecto_calls
    assert any("Renderizando video" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_action_exportar(handlers: ActionHandlers, mock_app: MockApp) -> None:
    with _capture_create_task():
        handlers.action_exportar()
    assert "exportar" in mock_app._requiere_proyecto_calls
    assert any("Exportando entregables" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_action_inyectar(handlers: ActionHandlers, mock_app: MockApp) -> None:
    with _capture_create_task():
        handlers.action_inyectar()
    assert "inyectar" in mock_app._requiere_capitulo_calls


def test_action_requiere_capitulo_rechaza(handlers: ActionHandlers, mock_app: MockApp) -> None:
    mock_app._requiere_capitulo = lambda _accion: None  # type: ignore[assignment]
    with _capture_create_task():
        handlers.action_redactar()
    assert not mock_app._tarea_calls


def test_action_requiere_proyecto_rechaza(handlers: ActionHandlers, mock_app: MockApp) -> None:
    mock_app._requiere_proyecto = lambda _accion: False  # type: ignore[assignment]
    with _capture_create_task():
        handlers.action_compilar()
    assert not mock_app._tarea_calls
    assert not any("compilar" in log for log in mock_app.logs)


def test_app_getattr_delega_a_action_handlers() -> None:
    """Textual resuelve action_* mediante __getattr__ de la app."""
    from herramientas.tui.app import MorgensternTUI

    dummy = MorgensternTUI.__new__(MorgensternTUI)
    dummy.action_handlers = ActionHandlers(dummy)
    assert callable(dummy.action_redactar)
    assert callable(dummy.action_tab)
    with pytest.raises(AttributeError):
        _ = dummy.atributo_inexistente
