"""Tests para el comando /modelo de la TUI."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from herramientas.tui.command_handlers import TUICommandHandlers


class _MockApp:
    """Mock mínimo de MorgensternTUI para testar /modelo."""

    def __init__(self) -> None:
        self.llm_client = SimpleNamespace(proveedor="kimi", model="kimi-k2.5")
        self.logs: list[str] = []
        self.notifications: list[tuple[str, dict[str, Any]]] = []
        self.cambios: list[tuple[str | None, str | None]] = []

    def _log(self, mensaje: str) -> None:
        self.logs.append(mensaje)

    def notify(self, mensaje: str, **kwargs: Any) -> None:
        self.notifications.append((mensaje, kwargs))

    def cambiar_llm_config(self, proveedor: str | None, modelo: str | None) -> None:
        self.cambios.append((proveedor, modelo))


@pytest.fixture
def app() -> _MockApp:
    return _MockApp()


@pytest.fixture
def handlers(app: _MockApp) -> TUICommandHandlers:
    return TUICommandHandlers(app)


def test_cmd_modelo_sin_args_muestra_actual(
    handlers: TUICommandHandlers, app: _MockApp
) -> None:
    handlers._cmd_modelo([])
    assert len(app.logs) == 1
    assert "kimi" in app.logs[0]
    assert "kimi-k2.5" in app.logs[0]


def test_cmd_modelo_cambia_solo_modelo(
    handlers: TUICommandHandlers, app: _MockApp
) -> None:
    handlers._cmd_modelo(["kimi-k2.6"])
    assert app.cambios == [(None, "kimi-k2.6")]


def test_cmd_modelo_cambia_proveedor_y_modelo_con_slash(
    handlers: TUICommandHandlers, app: _MockApp
) -> None:
    handlers._cmd_modelo(["openai/gpt-5.5"])
    assert app.cambios == [("openai", "gpt-5.5")]


def test_cmd_modelo_cambia_proveedor_y_modelo_separados(
    handlers: TUICommandHandlers, app: _MockApp
) -> None:
    handlers._cmd_modelo(["openai", "gpt-5.5"])
    assert app.cambios == [("openai", "gpt-5.5")]
