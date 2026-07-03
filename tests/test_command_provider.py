"""Tests para el proveedor de comandos de la TUI."""

from __future__ import annotations

import pytest

from herramientas.tui.command_provider import MorgenCommandProvider


class FakeApp:
    def __init__(self):
        self.comando: str | None = None
        self.prefill: str | None = None

    def _procesar_comando(self, comando: str) -> None:
        self.comando = comando

    def _focus_command_with_text(self, texto: str) -> None:
        self.prefill = texto


class FakeScreen:
    def __init__(self):
        self.app = FakeApp()


@pytest.fixture
def provider():
    return MorgenCommandProvider(FakeScreen())


async def test_discover_genera_hits(provider):
    hits = [hit async for hit in provider.discover()]
    assert len(hits) == len(MorgenCommandProvider.COMANDOS)


async def test_search_filtra_comandos(provider):
    hits = [hit async for hit in provider.search("help")]
    assert any("/help" in str(hit) for hit in hits)


def test_build_callback_ejecuta_comando(provider):
    callback = provider._build_callback("/help")
    callback()
    assert provider.app.comando == "/help"


def test_build_callback_prefill_argumentos(provider):
    callback = provider._build_callback("/chat")
    callback()
    assert provider.app.prefill == "/chat "
