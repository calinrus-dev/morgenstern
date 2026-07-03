"""Tests para ChatManager."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from herramientas.tui.chat_manager import ChatManager


def _make_node(
    tipo: str = "obra",
    proyecto: str | None = "demo",
    arco: str | None = None,
    capitulo: str | None = None,
    ruta: Path | None = None,
) -> Any:
    return SimpleNamespace(
        tipo=tipo,
        proyecto=proyecto,
        arco=arco,
        capitulo=capitulo,
        ruta=ruta,
    )


class MockApp:
    """Mock mínimo de MorgensternTUI para ChatManager."""

    def __init__(self, tmp_path: Path) -> None:
        self.chat_history: list[dict[str, Any]] = []
        self.chat_session = "default"
        self.active_project: str | None = "demo"
        self.active_node: Any = _make_node("capitulo", "demo", "001_arco", "001_cap")
        self.llm_client: Any | None = None
        self.notifications: list[tuple[str, dict[str, Any]]] = []
        self.logs: list[str] = []
        self._tmp_path = tmp_path
        self._widgets: dict[str, Any] = {
            "#chat-log": SimpleNamespace(
                clear=lambda: None,
                write=lambda _t, shrink=False: None,
            ),
        }

    def notify(self, mensaje: str, **kwargs: Any) -> None:
        self.notifications.append((mensaje, kwargs))

    def _log(self, mensaje: str) -> None:
        self.logs.append(mensaje)

    def _actualizar_status_bar(self) -> None:
        pass

    def query_one(self, selector: str, _type: Any = None) -> Any:
        return self._widgets.get(
            selector,
            SimpleNamespace(clear=lambda: None, write=lambda _t, shrink=False: None),
        )


@pytest.fixture
def mock_app(tmp_path: Path) -> MockApp:
    return MockApp(tmp_path)


@pytest.fixture
def manager(mock_app: MockApp) -> ChatManager:
    return ChatManager(mock_app)


def test_ruta_chat_persistente_con_capitulo(
    manager: ChatManager, mock_app: MockApp, tmp_path: Path, monkeypatch: Any
) -> None:
    class FakePaths:
        ROOT_DIR = tmp_path

    monkeypatch.setattr("herramientas.tui.chat_manager.paths_mod", FakePaths())
    ruta = manager._ruta_chat_persistente()
    assert ruta is not None
    assert ruta.name == "sesion_chat.json"
    assert "001_arco" in str(ruta)
    assert "001_cap" in str(ruta)


def test_ruta_chat_persistente_sesion_custom(
    manager: ChatManager, mock_app: MockApp, tmp_path: Path, monkeypatch: Any
) -> None:
    class FakePaths:
        ROOT_DIR = tmp_path

    monkeypatch.setattr("herramientas.tui.chat_manager.paths_mod", FakePaths())
    ruta = manager._ruta_chat_persistente("custom")
    assert ruta is not None
    assert ruta.name == "custom.json"
    assert ruta.parent.name == "chats"


def test_ruta_chat_persistente_sin_capitulo(
    manager: ChatManager, mock_app: MockApp
) -> None:
    mock_app.active_node = _make_node("proyecto", "demo")
    assert manager._ruta_chat_persistente() is None


def test_requiere_cap_chat(manager: ChatManager, mock_app: MockApp) -> None:
    assert manager._requiere_cap_chat() is True

    mock_app.active_node = _make_node("proyecto", "demo")
    assert manager._requiere_cap_chat() is False
    assert any("Selecciona un capítulo" in msg for msg, _ in mock_app.notifications)


def test_chat_nuevo(manager: ChatManager, mock_app: MockApp) -> None:
    manager._chat_nuevo(["brainstorm"])
    assert mock_app.chat_session == "brainstorm"
    assert any(e.get("rol") == "system" for e in mock_app.chat_history)


def test_chat_nuevo_sin_args(manager: ChatManager, mock_app: MockApp) -> None:
    manager._chat_nuevo([])
    assert mock_app.chat_session == "default"


def test_chat_borrar(manager: ChatManager, tmp_path: Path, monkeypatch: Any) -> None:
    class FakePaths:
        ROOT_DIR = tmp_path

    monkeypatch.setattr("herramientas.tui.chat_manager.paths_mod", FakePaths())
    app = MockApp(tmp_path)
    app.active_node = _make_node("capitulo", "demo", "001_arco", "001_cap")
    mgr = ChatManager(app)

    ruta = mgr._ruta_chat_persistente("test")
    assert ruta is not None
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("[]", encoding="utf-8")

    app.chat_session = "test"
    mgr._chat_borrar(["test"])
    assert not ruta.exists()
    assert app.chat_session == "default"


def test_chat_borrar_inexistente(manager: ChatManager, mock_app: MockApp) -> None:
    mock_app.active_node = _make_node("capitulo", "demo", "001_arco", "001_cap")
    manager._chat_borrar(["inexistente"])
    assert any("No existe" in msg for msg, _ in mock_app.notifications)


@pytest.mark.asyncio
async def test_enviar_chat_sin_proyecto(manager: ChatManager, mock_app: MockApp) -> None:
    mock_app.active_project = None
    await manager._enviar_chat("hola")
    assert any(e.get("rol") == "agente" for e in mock_app.chat_history)


@pytest.mark.asyncio
async def test_enviar_chat_sin_cliente(manager: ChatManager, mock_app: MockApp) -> None:
    mock_app.active_project = "demo"
    mock_app.llm_client = None
    await manager._enviar_chat("hola")
    assert any("cliente LLM" in e.get("mensaje", "") for e in mock_app.chat_history)
