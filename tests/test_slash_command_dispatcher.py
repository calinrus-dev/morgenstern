"""Tests para el despachador de comandos slash."""

from __future__ import annotations

import pytest

from herramientas.services.slash_command_dispatcher import SlashCommandDispatcher


class FakeApp:
    """Aplicación mínima para testar el dispatcher."""

    def __init__(self):
        self.logs: list[str] = []
        self.calls: list[tuple[str, list[str]]] = []

    def _log(self, mensaje: str) -> None:
        self.logs.append(mensaje)

    def _cmd_hola(self, args: list[str]) -> str:
        self.calls.append(("hola", args))
        return f"hola {' '.join(args)}"

    def _cmd_saludo_compuesto(self, args: list[str]) -> str:
        self.calls.append(("saludo_compuesto", args))
        return "ok"

    def metodo_normal(self) -> None:
        pass


@pytest.fixture
def app():
    return FakeApp()


@pytest.fixture
def dispatcher(app):
    return SlashCommandDispatcher(app)


def test_registra_handlers_automaticamente(dispatcher):
    assert "hola" in dispatcher.commands()
    assert "saludo_compuesto" in dispatcher.commands()
    assert "metodo_normal" not in dispatcher.commands()


def test_dispatch_ejecuta_handler(dispatcher, app):
    resultado = dispatcher.dispatch("/hola mundo")
    assert resultado == "hola mundo"
    assert app.calls == [("hola", ["mundo"])]
    assert any(">/hola mundo" in log for log in app.logs)


def test_dispatch_parsea_con_shlex(dispatcher, app):
    dispatcher.dispatch('/hola "dos palabras"')
    assert app.calls == [("hola", ["dos palabras"])]


def test_dispatch_comando_desconocido_muestra_error(dispatcher, app):
    resultado = dispatcher.dispatch("/inexistente")
    assert resultado is None
    assert any("Comando desconocido" in log for log in app.logs)


def test_dispatch_linea_vacia_no_hace_nada(dispatcher, app):
    resultado = dispatcher.dispatch("/")
    assert resultado is None
    assert app.calls == []


def test_commands_ordenados(dispatcher):
    assert dispatcher.commands() == sorted(dispatcher.commands())


class HandlerHost:
    """Objeto anfitrión que agrupa handlers, como TUICommandHandlers."""

    def __init__(self):
        self.logs: list[str] = []
        self.calls: list[tuple[str, list[str]]] = []

    def _log(self, mensaje: str) -> None:
        self.logs.append(mensaje)

    def _cmd_hola(self, args: list[str]) -> str:
        self.calls.append(("hola", args))
        return "hola"


def test_dispatcher_acepta_objeto_de_handlers():
    host = HandlerHost()
    dispatcher = SlashCommandDispatcher(host)
    assert "hola" in dispatcher.commands()
    dispatcher.dispatch("/hola mundo")
    assert host.calls == [("hola", ["mundo"])]
