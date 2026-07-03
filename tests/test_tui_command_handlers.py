"""Tests para los controladores de comandos slash de la TUI."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from herramientas.services.slash_command_dispatcher import SlashCommandDispatcher
from herramientas.tui.command_handlers import TUICommandHandlers


class MockApp:
    """Mock mínimo de MorgensternTUI para testar handlers."""

    def __init__(self) -> None:
        self.logs: list[str] = []
        self.notifications: list[tuple[str, dict[str, Any]]] = []
        self.tabs: list[str] = []
        self.ayuda_mostrada = False
        self.dark = False
        self.consola_cleared = False
        self.chat_log_cleared = False
        self.chat_history: list[dict[str, Any]] = [{"rol": "system", "mensaje": "hola"}]
        self.active_project: str | None = "demo"
        self.active_node: Any = SimpleNamespace(
            tipo="obra", proyecto="demo", arco=None, capitulo=None
        )
        self.state_machine = SimpleNamespace(modo=SimpleNamespace(name="MANUAL"))
        self._consola = SimpleNamespace(clear=lambda: setattr(self, "consola_cleared", True))
        self._chat_panel = SimpleNamespace(
            query_one=lambda _selector, _type=None: SimpleNamespace(
                clear=lambda: setattr(self, "chat_log_cleared", True)
            )
        )

    def _log(self, mensaje: str) -> None:
        self.logs.append(mensaje)

    def notify(self, mensaje: str, **kwargs: Any) -> None:
        self.notifications.append((mensaje, kwargs))

    def _mostrar_ayuda(self) -> None:
        self.ayuda_mostrada = True

    def action_tab(self, tab_id: str) -> None:
        self.tabs.append(tab_id)

    def _cargar_explorador(self) -> None:
        self.logs.append("explorador recargado")

    def query_one(self, selector: str, _type: Any = None) -> Any:
        if selector == "#consola":
            return self._consola
        if selector == "#chat-panel":
            return self._chat_panel
        return SimpleNamespace(
            update=lambda _text: None,
            clear=lambda: None,
            write=lambda _text: None,
        )


@pytest.fixture
def mock_app():
    return MockApp()


@pytest.fixture
def handlers(mock_app):
    return TUICommandHandlers(mock_app)


def test_handlers_tienen_metodos_cmd(handlers):
    nombres = [name for name in dir(handlers) if name.startswith("_cmd_")]
    assert "_cmd_help" in nombres
    assert "_cmd_clear" in nombres
    assert "_cmd_tema" in nombres
    assert "_cmd_exportar" in nombres


def test_dispatcher_con_handlers_registra_comandos(mock_app):
    dispatcher = SlashCommandDispatcher(TUICommandHandlers(mock_app))
    comandos = dispatcher.commands()
    assert "help" in comandos
    assert "clear" in comandos
    assert "tema" in comandos
    assert "exportar" in comandos


def test_cmd_help_delega_en_app(handlers, mock_app):
    handlers._cmd_help([])
    assert mock_app.ayuda_mostrada is True


def test_cmd_clear_delega_en_app(handlers, mock_app):
    handlers._cmd_clear([])
    assert mock_app.consola_cleared is True


def test_cmd_limpiar_chat_delega_en_app(handlers, mock_app):
    handlers._cmd_limpiar_chat([])
    assert mock_app.chat_history == []
    assert mock_app.chat_log_cleared is True


def test_cmd_tema_alterna_dark(handlers, mock_app):
    assert mock_app.dark is False
    handlers._cmd_tema([])
    assert mock_app.dark is True
    assert any("Tema cambiado" in msg for msg, _ in mock_app.notifications)


def test_cmd_reload_recarga_explorador(handlers, mock_app):
    handlers._cmd_reload([])
    assert "explorador recargado" in mock_app.logs
